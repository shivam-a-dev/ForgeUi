from fastapi import Request
from models import embedding_model
from fastapi import BackgroundTasks
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
import json, os, tempfile, uuid
from api.schemas import ProjectUpdateRequest
from fastapi import Body
from api.schemas import ProjectMetadata
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from api.auth import AuthenticatedUser, assert_project_access, get_current_user
from api.schemas import (
    ProjectResponse,
    ProjectCreateResponse,
    FileUploadResponse,
    CollectionCreateRequest,
    CollectionFileAddRequest,
    RestoreVersionRequest,
    PrepareEditRequest,
)
from config import get_settings
from supabase import create_client
from slowapi import Limiter
from slowapi.util import get_remote_address
from services.run_manager import run_manager

limiter = Limiter(key_func=get_remote_address)
router = APIRouter(prefix="/projects")
settings = get_settings()
supabase = create_client(settings.supabase_url, settings.supabase_secret_key.get_secret_value())
splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
# ── Project Management Endpoints ─────────────────────────────

@limiter.limit("10/minute")
@router.post("", response_model=ProjectCreateResponse)
async def create_project(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Initializes a new project owned by the current user, or reuses their existing empty project."""
    try:
        from graph import get_graph

        # 1. Restrict duplicate empty chats: check if an empty project already exists FOR THIS USER
        existing_empty = (
            supabase.table("projects")
            .select("*")
            .eq("owner_id", current_user.id)
            .eq("title", "New Project")
            .order("created_at", desc=True)
            .limit(5)
            .execute()
        )
        if existing_empty.data:
            for ep in existing_empty.data:
                existing_id = ep["id"]
                try:
                    # Check if any messages exist for this project
                    msg_check = supabase.table("messages").select("id").eq("project_id", existing_id).limit(1).execute()
                    if msg_check.data and len(msg_check.data) > 0:
                        continue  # Has messages, not empty!

                    # Check if run_manager has an active run
                    if run_manager.is_running(existing_id):
                        continue

                    # Genuinely empty project, reuse it
                    return {"project_id": existing_id, "title": "New Project", "message": "Reusing existing empty project."}
                except Exception as check_err:
                    print(f"[Warning] Failed to verify if project {existing_id} is empty: {check_err}")
                    continue

        # 2. Insert into Postgres stamped with owner_id
        response = (
            supabase.table("projects")
            .insert({"title": "New Project", "owner_id": current_user.id})
            .execute()
        )
        if not response.data:
            raise HTTPException(status_code=500, detail="Failed to create project record in database.")
        project_id = response.data[0]["id"]
        
        # 3. Initialize Storage folder
        folder_path = f"projects/{project_id}"
        try:
            supabase.storage.from_(settings.supabase_bucket).upload(f"{folder_path}/.keep", b"init")
        except Exception as storage_err:
            print(f"[Warning] Failed to initialize storage folder: {storage_err}")
        
        return {"project_id": project_id, "title": "New Project", "message": "Project initialized."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create project: {str(e)}")

@router.patch("/{project_id}", response_model=ProjectMetadata)
async def update_project_title(
    project_id: str,
    request: ProjectUpdateRequest = Body(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Allows the owner or an editor collaborator to rename the project."""
    await assert_project_access(project_id, current_user, required_role="editor")
    try:
        response = (
            supabase.table("projects")
            .update({"title": request.title, "updated_at": "NOW()"})
            .eq("id", project_id)
            .execute()
        )
        if not response.data:
            raise HTTPException(status_code=404, detail="Project not found")
        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update project title: {str(e)}")


@router.post("/{project_id}/upload-url")
async def get_upload_url(
    project_id: str,
    filename: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    await assert_project_access(project_id, current_user)
    try:
        file_path = f"projects/{project_id}/{filename}"
        
        response = supabase.storage.from_(settings.supabase_bucket).create_signed_upload_url(
            file_path
        )
        
        # Handle both snake_case and camelCase keys
        signed_url = response.get("signed_url") or response.get("signedURL")
        
        if not signed_url:
            raise HTTPException(status_code=500, detail="Could not create upload URL")
            
        return {
            "signed_url": signed_url,
            "token": response.get("token"),
            "file_path": file_path,
        }
    except HTTPException:
        raise
@router.get("/{project_id}/files/{filename}/url")
async def get_file_url(
    project_id: str,
    filename: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Returns a signed URL to view or download a project file (such as pasted images)."""
    await assert_project_access(project_id, current_user)
    try:
        file_path = f"projects/{project_id}/{filename}"
        res = supabase.storage.from_(settings.supabase_bucket).create_signed_url(file_path, expires_in=86400)
        signed_url = res.get("signedURL") or res.get("signed_url")
        if not signed_url:
            public_res = supabase.storage.from_(settings.supabase_bucket).get_public_url(file_path)
            signed_url = public_res if isinstance(public_res, str) else public_res.get("publicUrl")
        return {"url": signed_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate file URL: {str(e)}")




# ── 2. The Ingestion Worker (Background Job) ─────────────────────

def process_document_worker(project_id: str, file_path: str, filename: str):
    """
    This runs in the background (The Queue/Worker in your diagram).
    Downloads from Supabase, parses, chunks, embeds, and saves to pgvector.
    """
    print(f"[Worker] Starting ingestion for {filename}...")
    try:
        # 1. Download from Supabase
        file_bytes = supabase.storage.from_(settings.supabase_bucket).download(file_path)
        
        # 2. Parse / OCR
        image_extensions = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp')
        if any(filename.lower().endswith(ext) for ext in image_extensions):
            print(f"[Worker] File {filename} is an image. Stored in bucket, skipping text embedding.")
            return

        text = ""
        if filename.lower().endswith('.pdf'):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(file_bytes)
                tmp_path = tmp.name
            reader = PdfReader(tmp_path)
            for page in reader.pages:
                text += page.extract_text() or ""
            os.remove(tmp_path)
        else:
            text = file_bytes.decode("utf-8", errors="replace")

        # 3. Chunk
        chunks = splitter.split_text(text)
        if not chunks: return

        # 4. Embed
        vectors = embedding_model.embed_documents(chunks)
        
        # 5. Save to pgvector
        docs_to_insert = [
            {
                "project_id": project_id,
                "content": chunk,
                "metadata": {"source": filename},
                "embedding": vector
            }
            for chunk, vector in zip(chunks, vectors)
        ]
        supabase.table("documents").insert(docs_to_insert).execute()
        print(f"[Worker] Ingestion complete for {filename}. Embedded {len(chunks)} chunks.")
        
    except Exception as e:
        print(f"[Worker] Error processing {filename}: {e}")


@router.post("/{project_id}/ingest")
async def trigger_ingestion(
    project_id: str,
    filename: str,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Frontend calls this AFTER the file has been uploaded to Supabase via the Signed URL.
    This kicks off the background processing job.
    """
    await assert_project_access(project_id, current_user)
    try:
        file_path = f"projects/{project_id}/{filename}"
        background_tasks.add_task(process_document_worker, project_id, file_path, filename)
        return {"message": "File queued for ingestion.", "filename": filename}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to queue ingestion: {str(e)}")


from utils.project_title import derive_fallback_title


def _persist_healed_titles(healed_map: dict[str, str]) -> None:
    """Background task: persists healed titles back to Supabase so future fetches skip message lookups."""
    for pid, title in healed_map.items():
        try:
            supabase.table("projects").update({"title": title}).eq("id", pid).execute()
        except Exception as err:
            print(f"[get_projects] Background title heal failed for {pid}: {err}")


@router.get("", response_model=list[ProjectMetadata])
async def get_projects(
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetches projects owned by the current user, deduplicating ONLY genuinely empty 'New Project' rows and auto-healing untitled active projects."""
    try:
        import asyncio

        def _fetch():
            response = (
                supabase.table("projects")
                .select("*")
                .eq("owner_id", current_user.id)
                .order("created_at", desc=True)
                .execute()
            )
            owned_projects = response.data or []
            seen_ids = {p["id"] for p in owned_projects if p.get("id")}

            # Also include projects shared with current_user as collaborator (editor/viewer)
            shared_projects = []
            try:
                collab_ids: set[str] = set()
                by_uid = (
                    supabase.table("project_collaborators")
                    .select("project_id")
                    .eq("user_id", current_user.id)
                    .execute()
                )
                for r in (by_uid.data or []):
                    if r.get("project_id"):
                        collab_ids.add(str(r["project_id"]))
                if current_user.email:
                    by_email = (
                        supabase.table("project_collaborators")
                        .select("id, project_id, user_id")
                        .ilike("email", current_user.email.strip().lower())
                        .execute()
                    )
                    for r in (by_email.data or []):
                        if r.get("project_id"):
                            collab_ids.add(str(r["project_id"]))
                        if not r.get("user_id") and r.get("id"):
                            try:
                                supabase.table("project_collaborators").update(
                                    {"user_id": current_user.id, "updated_at": "NOW()"}
                                ).eq("id", r["id"]).execute()
                            except Exception:
                                pass
                missing_ids = [pid for pid in collab_ids if pid not in seen_ids]
                if missing_ids:
                    sh_res = (
                        supabase.table("projects")
                        .select("*")
                        .in_("id", missing_ids)
                        .order("created_at", desc=True)
                        .execute()
                    )
                    shared_projects = sh_res.data or []
            except Exception as sh_err:
                print(f"[get_projects] Shared projects lookup skipped: {sh_err}")

            all_projects = owned_projects + shared_projects

            new_proj_ids = [p["id"] for p in all_projects if p.get("title") == "New Project" and p.get("id")]
            non_empty_titles: dict[str, str] = {}

            if new_proj_ids:
                try:
                    # Project ONLY lightweight JSON path (app_name) instead of full metadata (which holds large generated_files blobs)
                    msg_res = (
                        supabase.table("messages")
                        .select("project_id, role, content, app_name:metadata->blueprint->>app_name")
                        .in_("project_id", new_proj_ids)
                        .order("created_at", desc=False)
                        .execute()
                    )
                    for m in (msg_res.data or []):
                        pid = m.get("project_id")
                        if not pid:
                            continue
                        bp_name = (m.get("app_name") or "").strip()
                        if bp_name and bp_name.lower() not in ("new project", "forgeui"):
                            non_empty_titles[pid] = bp_name
                        elif pid not in non_empty_titles and m.get("role") == "user" and m.get("content"):
                            non_empty_titles[pid] = derive_fallback_title(m["content"])
                        elif pid not in non_empty_titles:
                            non_empty_titles[pid] = "Untitled Project"
                except Exception as heal_err:
                    print(f"[get_projects] Warning checking messages for 'New Project' rows: {heal_err}")

            filtered = []
            to_heal_in_bg: dict[str, str] = {}
            has_seen_empty = False
            for p in all_projects:
                pid = p.get("id")
                if p.get("title") == "New Project":
                    if pid in non_empty_titles or (pid and run_manager.is_running(pid)):
                        healed_title = non_empty_titles.get(pid) or "Active Project"
                        p["title"] = healed_title
                        filtered.append(p)
                        if pid in non_empty_titles:
                            to_heal_in_bg[pid] = healed_title
                    elif not has_seen_empty:
                        filtered.append(p)
                        has_seen_empty = True
                else:
                    filtered.append(p)
            return filtered, to_heal_in_bg

        filtered_projects, to_heal = await asyncio.to_thread(_fetch)
        if to_heal:
            background_tasks.add_task(_persist_healed_titles, to_heal)
        return filtered_projects
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch projects: {str(e)}")

@router.get("/{project_id}", response_model=ProjectMetadata)
async def get_project(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetches metadata for a single project."""
    await assert_project_access(project_id, current_user)
    try:
        response = supabase.table("projects").select("*").eq("id", project_id).execute()
        if not response.data:
            raise HTTPException(status_code=404, detail="Project not found")
        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch project: {str(e)}")

@router.delete("/{project_id}")
async def delete_project(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Deletes a project and its files (owner only)."""
    await assert_project_access(project_id, current_user, required_role="owner")
    try:
        supabase.table("projects").delete().eq("id", project_id).eq("owner_id", current_user.id).execute()
        return {"message": "Project deleted successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete project: {str(e)}")


@router.get("/{project_id}/history")
async def get_project_history(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetches full chat history, timeline events, and UI artifacts for a project."""
    await assert_project_access(project_id, current_user)
    try:
        state = None
        try:
            import asyncio
            from graph import get_graph
            app = await get_graph()
            config = {"configurable": {"thread_id": f"thread-{project_id}"}}
            state = await asyncio.wait_for(app.aget_state(config), timeout=2.0)
        except Exception as state_err:
            print(f"[Project] Checkpointer aget_state skipped or timed out: {state_err}")
            state = None
        
        events = []
        react_code = None
        generated_files = None
        generated_dependencies = None
        screenshot_url = None
        user_request = None
        routes = None
        status = "idle"
        
        if state and state.values:
            vals = state.values
            user_request = vals.get("user_request")
            status = vals.get("status", "completed")
            react_code = vals.get("react_code")
            generated_files = vals.get("generated_files")
            generated_dependencies = vals.get("generated_dependencies")
            routes = vals.get("routes") or (vals.get("blueprint") or {}).get("routes")
            
            # 1. User prompt
            if user_request:
                events.append({
                    "node": "user",
                    "status": "completed",
                    "message": user_request
                })
            
            # 2. Planner
            if vals.get("plan"):
                events.append({
                    "node": "planner",
                    "status": "completed",
                    "message": f"Planner created {len(vals['plan'])} tasks."
                })
            
            # 3. Workers
            for r in vals.get("worker_results", []):
                agent_name = r.get("agent", "worker").replace("_", " ").title()
                events.append({
                    "node": "worker",
                    "status": "completed",
                    "message": f"{agent_name}: {r.get('title', 'Task completed')}"
                })
                
            # 4. Synthesizer
            if vals.get("blueprint"):
                events.append({
                    "node": "synthesize",
                    "status": "completed",
                    "message": "Blueprint synthesized."
                })
                
            # 5. Code Generator
            if react_code:
                events.append({
                    "node": "generate_code",
                    "status": "completed",
                    "message": f"Generated {len(react_code)} characters of code."
                })
                
            # 6. Render UI & fresh Screenshot URL from Supabase (only if a screenshot was actually captured)
            if vals.get("screenshot_path") or vals.get("screenshot_url"):
                try:
                    cloud_path = f"projects/{project_id}/screenshots/screenshot.png"
                    res = supabase.storage.from_(settings.supabase_bucket).create_signed_url(cloud_path, expires_in=86400)
                    screenshot_url = res.get("signedURL") or res.get("signed_url")
                except Exception:
                    screenshot_url = vals.get("screenshot_url")
                
            if screenshot_url:
                events.append({
                    "node": "render_ui",
                    "status": "completed",
                    "message": "Screenshot captured."
                })
                
            # 7. Visual Critic
            if vals.get("critique"):
                c = vals["critique"]
                is_app = c.get("is_approved", False)
                msg = "Critic Approved! UI looks great." if is_app else f"Critic found issues: {c.get('repair_instructions', '')}"
                events.append({
                    "node": "visual_critic",
                    "status": "completed" if is_app else "repairing",
                    "message": msg
                })

            # 8. Summary & Suggested Prompts
            summary_val = vals.get("summary", {})
            summary_message = summary_val.get("message")
            suggestions = summary_val.get("suggestions", [])
            if summary_message:
                events.append({
                    "node": "summary",
                    "status": "completed",
                    "message": summary_message,
                    "suggestions": suggestions
                })
            elif react_code and not suggestions:
                suggestions = ["Switch to dark theme", "Add search and filter bar", "Make responsive for mobile"]
        else:
            summary_message = None
            suggestions = []
            # Fallback: check Supabase storage directly in case legacy code artifact exists
            try:
                code_path = f"projects/{project_id}/ForgeUIPrototype.tsx"
                file_bytes = supabase.storage.from_(settings.supabase_bucket).download(code_path)
                react_code = file_bytes.decode("utf-8", errors="replace")
            except Exception:
                pass

            # Note: create_signed_url succeeds even on nonexistent paths, so only sign screenshot if code exists
            if react_code:
                try:
                    cloud_path = f"projects/{project_id}/screenshots/screenshot.png"
                    res = supabase.storage.from_(settings.supabase_bucket).create_signed_url(cloud_path, expires_in=86400)
                    screenshot_url = res.get("signedURL") or res.get("signed_url")
                except Exception:
                    pass
                
            if react_code or screenshot_url:
                suggestions = ["Switch to dark theme", "Add search and filter bar", "Make responsive for mobile"]
                if react_code:
                    events.append({
                        "node": "generate_code",
                        "status": "completed",
                        "message": f"Generated {len(react_code)} characters of code."
                    })
                if screenshot_url:
                    events.append({
                        "node": "render_ui",
                        "status": "completed",
                        "message": "Screenshot captured."
                    })

        # Discover uploaded project documents from Supabase storage
        uploaded_files = []
        try:
            storage_list = supabase.storage.from_(settings.supabase_bucket).list(f"projects/{project_id}")
            if storage_list:
                for it in storage_list:
                    name = it.get("name", "")
                    if (
                        name
                        and not name.startswith(".")
                        and name not in ("ForgeUIPrototype.tsx", "screenshots", "generated", "assets")
                        and it.get("id") is not None
                    ):
                        uploaded_files.append(name)
        except Exception as fle_err:
            print(f"Failed to list storage items for {project_id}: {fle_err}")

        # Query messages table for full multi-turn chat history
        chat_turns = []
        versions = []
        active_version = None
        active_version_turn_id = None
        reset_positions: set[int] = set()
        try:
            msg_res = supabase.table("messages").select("*").eq("project_id", project_id).order("created_at", desc=False).execute()
            messages_data = msg_res.data or []
            
            current_turn = None
            for m in messages_data:
                role = m.get("role")
                content = m.get("content", "")
                meta = m.get("metadata") or {}
                
                turn_id = meta.get("turn_id") or str(m["id"])
                if role == "user":
                    if meta.get("type") == "clarification_response":
                        target_turn = current_turn or (chat_turns[-1] if chat_turns else None)
                        if target_turn:
                            target_turn["answeredClarification"] = content
                            target_turn["clarification"] = None
                            target_turn["assistantMessage"] = None
                            is_active = run_manager.is_running(project_id)
                            target_turn["status"] = "working" if is_active else "error"
                            if not is_active:
                                target_turn["error"] = "Generation was interrupted. Please retry."
                            if not current_turn and chat_turns:
                                current_turn = chat_turns.pop()
                        continue

                    # If this is a duplicate user prompt immediately following an empty turn with identical content, ignore duplicate
                    if current_turn and current_turn.get("userPrompt", "").strip() == content.strip() and not current_turn.get("assistantMessage") and not current_turn.get("steps") and not current_turn.get("clarification"):
                        continue

                    if current_turn:
                        chat_turns.append(current_turn)
                    current_turn = {
                        "id": turn_id,
                        "userPrompt": content,
                        "attachedFiles": meta.get("attached_files", []),
                        "assistantMessage": None,
                        "steps": [],
                        "suggestions": [],
                        "status": "completed",
                        "clarification": None,
                        "isClarificationResponse": False,
                        "userCreatedAt": m.get("created_at"),
                        "created_at": m.get("created_at"),
                    }
                elif role == "assistant":
                    if meta.get("type") == "reset_baseline":
                        if current_turn:
                            chat_turns.append(current_turn)
                            current_turn = None
                        reset_positions.add(len(chat_turns))
                        continue
                    clean_content = content
                    if clean_content.lower().startswith("request blocked:"):
                        clean_content = clean_content[len("request blocked:"):].strip()
                    elif clean_content.lower().startswith("request blocked"):
                        clean_content = clean_content[len("request blocked"):].lstrip(": ").strip()

                    raw_steps = meta.get("steps", [])
                    has_real_steps = any(s.get("node") not in ("error", "blocked") for s in raw_steps if isinstance(s, dict))
                    clean_steps = raw_steps if has_real_steps else []
                    
                    is_error_message = (
                        meta.get("status") == "error"
                        or clean_content.lower().startswith("generation failed")
                        or "consuming input failed" in clean_content.lower()
                        or "server closed the connection" in clean_content.lower()
                        or bool(meta.get("error"))
                    )

                    is_clarification = meta.get("type") == "clarification"
                    is_restore = meta.get("type") == "restore"
                    clarification_data = meta.get("clarification") if is_clarification else None

                    if is_error_message:
                        status_val = "error"
                        error_val = meta.get("error") or clean_content
                        clean_content = None  # Do NOT show raw system failure as AI response!
                        suggestions_val = []
                    elif is_clarification:
                        status_val = meta.get("status", "awaiting_input")
                        error_val = None
                        suggestions_val = []
                    else:
                        status_val = meta.get("status", "completed")
                        error_val = None
                        suggestions_val = meta.get("suggestions", [])

                    if is_restore:
                        if current_turn:
                            chat_turns.append(current_turn)
                            current_turn = None
                        restored_from_v = meta.get("restored_from_version")
                        current_turn = {
                            "id": turn_id,
                            "userPrompt": f"Restored v{restored_from_v}" if restored_from_v else "Restored version",
                            "attachedFiles": [],
                            "assistantMessage": clean_content,
                            "steps": [],
                            "suggestions": [],
                            "status": "completed",
                            "error": None,
                            "clarification": None,
                            "isRestore": True,
                            "restoredFromVersion": restored_from_v,
                            "restoredFromTurnId": meta.get("restored_from_turn_id"),
                            "previousVersion": meta.get("previous_version"),
                            "previousTurnId": meta.get("previous_turn_id"),
                        }
                    elif not current_turn:
                        current_turn = {
                            "id": turn_id,
                            "userPrompt": "UI Request",
                            "attachedFiles": [],
                            "assistantMessage": clean_content,
                            "steps": clean_steps,
                            "suggestions": suggestions_val,
                            "status": status_val,
                            "error": error_val,
                            "clarification": clarification_data,
                        }
                    else:
                        if meta.get("turn_id"):
                            current_turn["id"] = meta["turn_id"]
                        current_turn["assistantMessage"] = clean_content
                        current_turn["steps"] = clean_steps
                        current_turn["suggestions"] = suggestions_val
                        current_turn["status"] = status_val
                        current_turn["error"] = error_val
                        current_turn["clarification"] = clarification_data
                    
                    turn_screenshot = meta.get("screenshot_url")
                    turn_code = meta.get("react_code")
                    turn_files = meta.get("generated_files")
                    turn_deps = meta.get("generated_dependencies")
                    turn_routes = meta.get("routes") or (meta.get("blueprint") or {}).get("routes")

                    current_turn["screenshot_url"] = turn_screenshot
                    current_turn["react_code"] = turn_code
                    current_turn["generated_files"] = turn_files
                    current_turn["generated_dependencies"] = turn_deps
                    current_turn["routes"] = turn_routes
                    current_turn["assistantCreatedAt"] = m.get("created_at")
                    current_turn["created_at"] = m.get("created_at")

                    if turn_routes:
                        routes = turn_routes

                    if turn_screenshot:
                        screenshot_url = turn_screenshot
                    if turn_code:
                        react_code = turn_code
                    if turn_files:
                        generated_files = turn_files
                    if turn_deps:
                        generated_dependencies = turn_deps
                    chat_turns.append(current_turn)
                    current_turn = None
            if current_turn:
                chat_turns.append(current_turn)

            # Dismiss ghost clarification cards on any historical turn that is no longer the active tail
            for i, t in enumerate(chat_turns):
                if i < len(chat_turns) - 1 and t.get("clarification"):
                    t["clarification"] = None
                    if t.get("status") == "awaiting_input":
                        t["status"] = "completed"

            # Build generation history versions list and assign version numbers
            # Restore checkpoints point back to an existing version rather than minting a phantom newer vN
            versions = []
            v_num = 1
            active_version = None
            active_version_turn_id = None
            for turn in chat_turns:
                if turn.get("isRestore"):
                    active_version = turn.get("restoredFromVersion") or active_version
                    active_version_turn_id = turn.get("restoredFromTurnId") or active_version_turn_id
                    continue
                if turn.get("generated_files") or turn.get("react_code"):
                    turn["version"] = v_num
                    versions.append({
                        "version": v_num,
                        "turn_id": turn.get("id"),
                        "user_prompt": turn.get("userPrompt"),
                        "created_at": turn.get("created_at"),
                        "screenshot_url": turn.get("screenshot_url"),
                        "files_count": len(turn.get("generated_files") or {}),
                        "summary_message": turn.get("assistantMessage"),
                    })
                    active_version = v_num
                    active_version_turn_id = turn.get("id")
                    v_num += 1

            # Compute active branch via parent-chain tracking so any undone/reverted/superseded turns
            # are marked `isReverted = True` (and automatically un-reverted if the user Redos/Restores them)
            parent_map: dict[int, int | None] = {}
            current_head_idx: int | None = None
            for idx, turn in enumerate(chat_turns):
                if idx in reset_positions:
                    current_head_idx = None
                if turn.get("isRestore"):
                    target_tid = turn.get("restoredFromTurnId")
                    target_ver = turn.get("restoredFromVersion")
                    matched_idx = next(
                        (
                            j for j, cand in enumerate(chat_turns[:idx])
                            if not cand.get("isRestore")
                            and ((target_tid and cand.get("id") == target_tid) or (target_ver and cand.get("version") == target_ver))
                        ),
                        None,
                    )
                    if matched_idx is not None:
                        current_head_idx = matched_idx
                else:
                    parent_map[idx] = current_head_idx
                    current_head_idx = idx
            if len(chat_turns) in reset_positions:
                current_head_idx = None

            active_branch_indices: set[int] = set()
            cursor = current_head_idx
            seen_guard: set[int] = set()
            while cursor is not None and cursor not in seen_guard:
                seen_guard.add(cursor)
                active_branch_indices.add(cursor)
                cursor = parent_map.get(cursor)

            for idx, turn in enumerate(chat_turns):
                if not turn.get("isRestore"):
                    turn["isReverted"] = idx not in active_branch_indices

            # If a generation is currently active in the background, reflect it in chat_turns and status
            if run_manager.is_running(project_id):
                status = "working"
                live_steps = []
                run_obj = run_manager._runs.get(project_id)
                if run_obj:
                    for evt in run_obj.events:
                        if evt.get("event") == "graph_update" and evt.get("data"):
                            try:
                                d = json.loads(evt["data"])
                                if d.get("node") and d["node"] not in ("guardrail", "user", "summary", "status", "clarify"):
                                    live_steps.append(d)
                            except Exception:
                                pass

                if chat_turns:
                    latest = chat_turns[-1]
                    # Check if latest turn belongs to the active run
                    is_for_active_run = (
                        (run_obj and run_obj.turn_id and latest.get("id") == run_obj.turn_id)
                        or (run_obj and run_obj.user_request and latest.get("userPrompt", "").strip() == run_obj.user_request.strip())
                        or latest.get("clarification") is not None
                        or latest.get("answeredClarification") is not None
                        or latest.get("status") in ("working", "awaiting_input")
                    )

                    if is_for_active_run:
                        if run_obj and run_obj.status == "awaiting_input":
                            latest["status"] = "awaiting_input"
                            if run_obj.clarification:
                                latest["clarification"] = run_obj.clarification
                        else:
                            latest["status"] = "working"
                            if live_steps:
                                latest["steps"] = live_steps
                    else:
                        # Only append a live turn if the active run represents a brand new prompt that has not been saved to DB yet
                        prompt_text = run_obj.user_request if run_obj else "Generating UI..."
                        already_has_prompt = any(t.get("userPrompt", "").strip() == prompt_text.strip() for t in chat_turns)
                        if not already_has_prompt:
                            chat_turns.append({
                                "id": f"turn-live-{project_id}",
                                "userPrompt": prompt_text,
                                "attachedFiles": [],
                                "assistantMessage": None,
                                "steps": live_steps,
                                "suggestions": [],
                                "status": "working",
                            })
                elif run_obj:
                    chat_turns.append({
                        "id": f"turn-live-{project_id}",
                        "userPrompt": run_obj.user_request,
                        "attachedFiles": [],
                        "assistantMessage": None,
                        "steps": live_steps,
                        "suggestions": [],
                        "status": "working",
                    })
            else:
                # Backend is not running: clean up stale "working" statuses from Postgres checkpoints
                has_error = any(t.get("status") == "error" for t in chat_turns)
                if status == "working":
                    if has_error and not react_code:
                        status = "failed"
                    elif react_code:
                        status = "completed"
                    else:
                        status = "idle"
                for turn in chat_turns:
                    if turn.get("status") == "working":
                        turn["status"] = "error"
                        turn["error"] = turn.get("error") or "Generation was interrupted. Please retry."

            # Guaranteed deduplication: never return adjacent duplicate user prompts
            deduped_turns = []
            for t in chat_turns:
                if deduped_turns:
                    prev = deduped_turns[-1]
                    if prev.get("userPrompt", "").strip() == t.get("userPrompt", "").strip():
                        # Merge t into prev
                        if t.get("clarification") and not prev.get("answeredClarification"):
                            prev["clarification"] = t["clarification"]
                        if t.get("answeredClarification"):
                            prev["answeredClarification"] = t["answeredClarification"]
                            prev["clarification"] = None
                        if len(t.get("steps") or []) > len(prev.get("steps") or []):
                            prev["steps"] = t["steps"]
                        if t.get("status") in ("working", "awaiting_input"):
                            prev["status"] = t["status"]
                        if t.get("assistantMessage") and not prev.get("assistantMessage"):
                            prev["assistantMessage"] = t["assistantMessage"]
                        continue
                deduped_turns.append(t)
            chat_turns = deduped_turns
        except Exception as msg_err:
            print(f"Failed to query messages table for {project_id}: {msg_err}")

        # Backward compat: if no generated_files but react_code exists, construct a single-file map
        if not generated_files and react_code:
            generated_files = {"src/App.tsx": react_code}

        project_title = "New Project"
        try:
            proj_row = supabase.table("projects").select("title").eq("id", project_id).single().execute()
            if proj_row.data and proj_row.data.get("title"):
                project_title = proj_row.data["title"]
        except Exception:
            pass

        return {
            "project_id": project_id,
            "title": project_title,
            "user_request": user_request,
            "status": status,
            "events": events,
            "react_code": react_code,
            "generated_files": generated_files,
            "generated_dependencies": generated_dependencies or {},
            "routes": routes or [],
            "screenshot_url": screenshot_url,
            "summary_message": summary_message,
            "suggestions": suggestions,
            "files": uploaded_files,
            "chat_turns": chat_turns,
            "versions": versions,
            "active_version": active_version,
            "active_version_turn_id": active_version_turn_id,
        }
    except Exception as e:
        print(f"Failed to fetch history for project {project_id}: {e}")
        return {
            "project_id": project_id,
            "user_request": None,
            "status": "idle",
            "events": [],
            "react_code": None,
            "generated_files": None,
            "generated_dependencies": {},
            "screenshot_url": None,
            "summary_message": None,
            "suggestions": [],
            "files": [],
            "chat_turns": []
        }

def _classify_file(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext in ("png", "jpg", "jpeg", "webp", "gif", "svg", "bmp", "ico", "avif"):
        return "image"
    if ext in ("mp4", "webm", "mov", "avi", "mkv"):
        return "video"
    return "document"

@router.get("/{project_id}/files")
async def get_project_files(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Returns rich metadata and signed URLs for all uploaded files in the project."""
    await assert_project_access(project_id, current_user)
    try:
        storage_list = supabase.storage.from_(settings.supabase_bucket).list(f"projects/{project_id}")
        uploaded_names = []
        file_details = []

        # Fetch collection mappings for this project
        col_files_res = supabase.table("collection_files").select("collection_id, filename").eq("project_id", project_id).execute()
        file_to_cols: dict[str, list[str]] = {}
        for row in (col_files_res.data or []):
            fname = row.get("filename")
            cid = row.get("collection_id")
            if fname and cid:
                file_to_cols.setdefault(fname, []).append(cid)

        if storage_list:
            for it in storage_list:
                name = it.get("name", "")
                if (
                    not name
                    or name.startswith(".")
                    or name in ("ForgeUIPrototype.tsx", "screenshots", "generated", "assets")
                    or it.get("id") is None
                ):
                    continue

                uploaded_names.append(name)
                ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
                category = _classify_file(name)

                # Generate a signed URL for thumbnail preview or download
                file_path = f"projects/{project_id}/{name}"
                signed_url = None
                try:
                    res = supabase.storage.from_(settings.supabase_bucket).create_signed_url(file_path, expires_in=86400)
                    signed_url = res.get("signedURL") or res.get("signed_url")
                except Exception:
                    pass

                meta = it.get("metadata") or {}
                size = meta.get("size") or meta.get("contentLength") or 0
                created_at = it.get("created_at") or it.get("updated_at")

                file_details.append({
                    "name": name,
                    "category": category,
                    "extension": ext,
                    "size": size,
                    "created_at": created_at,
                    "url": signed_url,
                    "collection_ids": file_to_cols.get(name, []),
                })

        return {
            "files": uploaded_names,
            "file_details": file_details,
        }
    except Exception as e:
        print(f"Error fetching files for {project_id}: {e}")
        return {"files": [], "file_details": []}


@router.delete("/{project_id}/files/{filename}")
async def delete_project_file(
    project_id: str,
    filename: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Deletes an uploaded file from Supabase storage, collection associations, and document embeddings."""
    await assert_project_access(project_id, current_user)
    try:
        file_path = f"projects/{project_id}/{filename}"
        # 1. Remove from storage
        supabase.storage.from_(settings.supabase_bucket).remove([file_path])
        # 2. Remove from collection_files
        supabase.table("collection_files").delete().eq("project_id", project_id).eq("filename", filename).execute()
        # 3. Remove from documents table embeddings if present
        try:
            supabase.table("documents").delete().eq("project_id", project_id).filter("metadata->>source", "eq", filename).execute()
        except Exception:
            pass

        return {"message": f"File '{filename}' deleted successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {str(e)}")


@router.get("/{project_id}/collections")
async def get_project_collections(
    project_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetches all collections with file counts and assigned filenames for a project."""
    await assert_project_access(project_id, current_user)
    try:
        cols_res = supabase.table("collections").select("*").eq("project_id", project_id).order("created_at", desc=False).execute()
        collections = cols_res.data or []

        col_files_res = supabase.table("collection_files").select("collection_id, filename").eq("project_id", project_id).execute()
        files_by_col: dict[str, list[str]] = {}
        for row in (col_files_res.data or []):
            cid = row.get("collection_id")
            fname = row.get("filename")
            if cid and fname:
                files_by_col.setdefault(cid, []).append(fname)

        result = []
        for col in collections:
            cid = col["id"]
            assigned = files_by_col.get(cid, [])
            result.append({
                "id": cid,
                "name": col["name"],
                "project_id": col["project_id"],
                "created_at": col.get("created_at"),
                "file_count": len(assigned),
                "filenames": assigned,
            })
        return {"collections": result}
    except Exception as e:
        print(f"Error fetching collections for {project_id}: {e}")
        return {"collections": []}


@router.post("/{project_id}/collections")
async def create_project_collection(
    project_id: str,
    payload: CollectionCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Creates a new collection folder within a project."""
    await assert_project_access(project_id, current_user)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Collection name cannot be empty.")
    try:
        res = supabase.table("collections").insert({
            "project_id": project_id,
            "name": name,
        }).execute()
        created = (res.data or [{}])[0]
        return {
            "collection": {
                "id": created.get("id"),
                "name": created.get("name", name),
                "project_id": project_id,
                "file_count": 0,
                "filenames": [],
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create collection: {str(e)}")


@router.delete("/{project_id}/collections/{collection_id}")
async def delete_project_collection(
    project_id: str,
    collection_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Deletes a collection."""
    await assert_project_access(project_id, current_user)
    try:
        supabase.table("collections").delete().eq("id", collection_id).eq("project_id", project_id).execute()
        return {"message": "Collection deleted successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete collection: {str(e)}")


@router.post("/{project_id}/collections/{collection_id}/files")
async def add_files_to_collection(
    project_id: str,
    collection_id: str,
    payload: CollectionFileAddRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Adds files to a collection."""
    await assert_project_access(project_id, current_user)
    try:
        rows = [
            {
                "collection_id": collection_id,
                "project_id": project_id,
                "filename": fn,
            }
            for fn in payload.filenames
        ]
        if rows:
            supabase.table("collection_files").upsert(rows, on_conflict="collection_id,filename").execute()
        return {"message": f"Added {len(payload.filenames)} file(s) to collection."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to add files to collection: {str(e)}")


@router.delete("/{project_id}/collections/{collection_id}/files/{filename}")
async def remove_file_from_collection(
    project_id: str,
    collection_id: str,
    filename: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Removes a file from a collection."""
    await assert_project_access(project_id, current_user)
    try:
        supabase.table("collection_files").delete().eq("collection_id", collection_id).eq("filename", filename).execute()
        return {"message": f"Removed '{filename}' from collection."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to remove file from collection: {str(e)}")


def _sync_restored_storage_bg(
    project_id: str,
    generated_files: dict | None,
    react_code: str | None,
    screenshot_url: str | None,
) -> None:
    """Best-effort background sync of restored files and baseline screenshot to Supabase Storage."""
    try:
        if react_code:
            supabase.storage.from_(settings.supabase_bucket).upload(
                f"projects/{project_id}/ForgeUIPrototype.tsx",
                react_code.encode("utf-8"),
                {"content-type": "text/plain", "upsert": "true"},
            )
        for fpath, fcode in (generated_files or {}).items():
            if not isinstance(fcode, str):
                continue
            clean_fpath = fpath.lstrip("/")
            supabase.storage.from_(settings.supabase_bucket).upload(
                f"projects/{project_id}/generated/{clean_fpath}",
                fcode.encode("utf-8"),
                {"content-type": "text/plain", "upsert": "true"},
            )
        if screenshot_url and isinstance(screenshot_url, str) and screenshot_url.startswith("http"):
            import urllib.request

            with urllib.request.urlopen(screenshot_url, timeout=8) as resp:
                img_bytes = resp.read()
            if img_bytes:
                supabase.storage.from_(settings.supabase_bucket).upload(
                    f"projects/{project_id}/screenshots/screenshot.png",
                    img_bytes,
                    {"content-type": "image/png", "upsert": "true"},
                )
    except Exception as sync_err:
        print(f"[Restore] Background storage sync note for {project_id}: {sync_err}")


@router.post("/{project_id}/restore")
async def restore_project_version(
    project_id: str,
    background_tasks: BackgroundTasks,
    payload: RestoreVersionRequest = Body(default_factory=RestoreVersionRequest),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Non-destructive Lovable-style version restore / Undo latest edit ($0 LLM cost).
    Copies the target snapshot's full code, dependencies, blueprint, routes, and screenshot
    into a new forward restore checkpoint so history is never lost and redo is always 1 click away.
    """
    await assert_project_access(project_id, current_user)
    if run_manager.is_running(project_id):
        raise HTTPException(status_code=409, detail="Cannot restore while a generation is currently running.")

    try:
        msg_res = (
            supabase.table("messages")
            .select("*")
            .eq("project_id", project_id)
            .order("created_at", desc=False)
            .execute()
        )
        messages_data = msg_res.data or []

        # Reconstruct exact version list matching GET /{project_id}/history (only genuine edits get v1, v2, v3...)
        versions_list: list[dict] = []
        current_active: dict | None = None
        pending_user_turn_id: str | None = None
        v_num = 1

        for m in messages_data:
            role = m.get("role")
            meta = m.get("metadata") or {}
            msg_turn_id = meta.get("turn_id") or str(m["id"])

            if role == "user":
                if meta.get("type") == "clarification_response":
                    continue
                pending_user_turn_id = msg_turn_id
            elif role == "assistant":
                if meta.get("type") == "reset_baseline":
                    current_active = None
                    pending_user_turn_id = None
                    continue
                is_restore = meta.get("type") == "restore"
                effective_turn_id = (
                    msg_turn_id
                    if (is_restore or meta.get("turn_id") or not pending_user_turn_id)
                    else pending_user_turn_id
                )
                pending_user_turn_id = None

                if is_restore:
                    restored_tid = meta.get("restored_from_turn_id")
                    restored_ver = meta.get("restored_from_version")
                    matched = next(
                        (v for v in versions_list if (restored_tid and v["turn_id"] == restored_tid) or (restored_ver and v["version"] == restored_ver)),
                        None,
                    )
                    if matched:
                        current_active = matched
                    continue

                if meta.get("generated_files") or meta.get("react_code"):
                    entry = {
                        "version": v_num,
                        "turn_id": effective_turn_id,
                        "meta": meta,
                    }
                    versions_list.append(entry)
                    current_active = entry
                    v_num += 1

        if len(versions_list) < 2 or not current_active:
            raise HTTPException(status_code=400, detail="No earlier version available to restore.")

        requested_turn_id = (payload.turn_id or "").strip() if payload else ""

        if requested_turn_id:
            target = next((v for v in versions_list if v["turn_id"] == requested_turn_id), None)
            if not target:
                raise HTTPException(status_code=404, detail="Requested version snapshot was not found.")
            if target["turn_id"] == current_active["turn_id"]:
                raise HTTPException(status_code=400, detail="That version is already active.")
        else:
            # Default: Undo latest edit -> immediately preceding version before current_active
            cur_idx = next((i for i, v in enumerate(versions_list) if v["turn_id"] == current_active["turn_id"]), len(versions_list) - 1)
            if cur_idx <= 0:
                raise HTTPException(status_code=400, detail="Already at the earliest version (v1).")
            target = versions_list[cur_idx - 1]

        target_meta = target["meta"]
        target_code = target_meta.get("react_code")
        target_files = target_meta.get("generated_files") or ({"src/App.tsx": target_code} if target_code else {})
        target_deps = target_meta.get("generated_dependencies") or {}
        target_bp = target_meta.get("blueprint")
        target_routes = target_meta.get("routes") or (target_bp.get("routes") if isinstance(target_bp, dict) else []) or []
        target_screenshot = target_meta.get("screenshot_url")

        new_turn_id = f"turn-restore-{uuid.uuid4().hex[:8]}"
        restored_from_v = target["version"]
        previous_v = current_active["version"]

        restore_meta = {
            "type": "restore",
            "status": "completed",
            "turn_id": new_turn_id,
            "restored_from_version": restored_from_v,
            "restored_from_turn_id": target["turn_id"],
            "previous_version": previous_v,
            "previous_turn_id": current_active["turn_id"],
            "steps": [],
            "suggestions": [],
            "screenshot_url": target_screenshot,
            "blueprint": target_bp,
            "routes": target_routes,
            "react_code": target_code,
            "generated_files": target_files,
            "generated_dependencies": target_deps,
        }

        supabase.table("messages").insert({
            "project_id": project_id,
            "role": "assistant",
            "content": f"Restored v{restored_from_v}.",
            "metadata": restore_meta,
        }).execute()

        # Keep in-memory RunManager synchronized so the very next follow-up builds on top of the restored snapshot
        await run_manager.sync_restored_state(
            project_id,
            generated_files=target_files,
            react_code=target_code,
            generated_dependencies=target_deps,
            blueprint=target_bp,
            routes=target_routes,
            screenshot_url=target_screenshot,
        )

        # Keep Supabase Storage & Critic baseline screenshot aligned without delaying response
        background_tasks.add_task(
            _sync_restored_storage_bg,
            project_id,
            target_files,
            target_code,
            target_screenshot,
        )

        return {
            "project_id": project_id,
            "turn_id": new_turn_id,
            "version": restored_from_v,
            "restored_from_version": restored_from_v,
            "restored_from_turn_id": target["turn_id"],
            "previous_version": previous_v,
            "previous_turn_id": current_active["turn_id"],
            "generated_files": target_files,
            "react_code": target_code,
            "generated_dependencies": target_deps,
            "routes": target_routes,
            "screenshot_url": target_screenshot,
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"[Restore] Failed to restore version for {project_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to restore version: {str(e)}")


@router.post("/{project_id}/prepare-edit")
async def prepare_edit_turn(
    project_id: str,
    background_tasks: BackgroundTasks,
    payload: PrepareEditRequest = Body(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Revert active project state to the exact snapshot immediately BEFORE `payload.turn_id`
    so the user can edit & resend that prompt cleanly while preserving all prior/later
    versions in chat history (reapplicable anytime).
    """
    await assert_project_access(project_id, current_user)
    if run_manager.is_running(project_id):
        raise HTTPException(status_code=409, detail="Cannot edit and revert while a generation is running.")

    target_turn_id = (payload.turn_id or "").strip()
    if not target_turn_id:
        raise HTTPException(status_code=400, detail="turn_id is required.")

    try:
        msg_res = (
            supabase.table("messages")
            .select("*")
            .eq("project_id", project_id)
            .order("created_at", desc=False)
            .execute()
        )
        messages_data = msg_res.data or []

        versions_list: list[dict] = []
        current_active: dict | None = None
        state_before_pending_user: dict | None = None
        pending_user_turn_id: str | None = None
        found_target = False
        state_before_target: dict | None = None
        v_num = 1

        for m in messages_data:
            role = m.get("role")
            meta = m.get("metadata") or {}
            msg_turn_id = meta.get("turn_id") or str(m["id"])

            if role == "user":
                if meta.get("type") == "clarification_response":
                    continue
                pending_user_turn_id = msg_turn_id
                state_before_pending_user = current_active
                if not found_target and (msg_turn_id == target_turn_id or str(m["id"]) == target_turn_id):
                    found_target = True
                    state_before_target = current_active
            elif role == "assistant":
                if meta.get("type") == "reset_baseline":
                    current_active = None
                    pending_user_turn_id = None
                    continue

                is_restore = meta.get("type") == "restore"
                effective_turn_id = (
                    msg_turn_id
                    if (is_restore or meta.get("turn_id") or not pending_user_turn_id)
                    else pending_user_turn_id
                )

                if not found_target and (effective_turn_id == target_turn_id or msg_turn_id == target_turn_id):
                    found_target = True
                    state_before_target = state_before_pending_user

                pending_user_turn_id = None

                if is_restore:
                    restored_tid = meta.get("restored_from_turn_id")
                    restored_ver = meta.get("restored_from_version")
                    matched = next(
                        (v for v in versions_list if (restored_tid and v["turn_id"] == restored_tid) or (restored_ver and v["version"] == restored_ver)),
                        None,
                    )
                    if matched:
                        current_active = matched
                    continue

                if meta.get("generated_files") or meta.get("react_code"):
                    entry = {
                        "version": v_num,
                        "turn_id": effective_turn_id,
                        "meta": meta,
                    }
                    versions_list.append(entry)
                    current_active = entry
                    v_num += 1

        if not found_target:
            raise HTTPException(status_code=404, detail="Target message turn was not found.")

        # Case 1: Editing the initial prompt (no prior version existed before it) -> fresh baseline
        if state_before_target is None:
            reset_turn_id = f"turn-reset-{uuid.uuid4().hex[:8]}"
            supabase.table("messages").insert({
                "project_id": project_id,
                "role": "assistant",
                "content": "Reverted to initial blank state for edited prompt.",
                "metadata": {
                    "type": "reset_baseline",
                    "status": "completed",
                    "turn_id": reset_turn_id,
                    "edited_turn_id": target_turn_id,
                },
            }).execute()
            await run_manager.sync_restored_state(
                project_id,
                generated_files=None,
                react_code=None,
                generated_dependencies={},
                blueprint=None,
                routes=[],
                screenshot_url=None,
            )
            return {
                "project_id": project_id,
                "mode": "reset_fresh",
                "restored_from_version": None,
                "restored_from_turn_id": None,
                "generated_files": None,
                "react_code": None,
                "generated_dependencies": {},
                "routes": [],
                "screenshot_url": None,
            }

        # Case 2: Editing a follow-up prompt -> revert active state to the snapshot right before this turn
        target_meta = state_before_target["meta"]
        target_code = target_meta.get("react_code")
        target_files = target_meta.get("generated_files") or ({"src/App.tsx": target_code} if target_code else {})
        target_deps = target_meta.get("generated_dependencies") or {}
        target_bp = target_meta.get("blueprint")
        target_routes = target_meta.get("routes") or (target_bp.get("routes") if isinstance(target_bp, dict) else []) or []
        target_screenshot = target_meta.get("screenshot_url")

        restored_from_v = state_before_target["version"]
        previous_v = current_active["version"] if current_active else restored_from_v
        previous_tid = current_active["turn_id"] if current_active else state_before_target["turn_id"]

        if not current_active or current_active["turn_id"] != state_before_target["turn_id"]:
            new_turn_id = f"turn-restore-{uuid.uuid4().hex[:8]}"
            restore_meta = {
                "type": "restore",
                "status": "completed",
                "turn_id": new_turn_id,
                "restored_from_version": restored_from_v,
                "restored_from_turn_id": state_before_target["turn_id"],
                "previous_version": previous_v,
                "previous_turn_id": previous_tid,
                "steps": [],
                "suggestions": [],
                "screenshot_url": target_screenshot,
                "blueprint": target_bp,
                "routes": target_routes,
                "react_code": target_code,
                "generated_files": target_files,
                "generated_dependencies": target_deps,
            }
            supabase.table("messages").insert({
                "project_id": project_id,
                "role": "assistant",
                "content": f"Restored v{restored_from_v}.",
                "metadata": restore_meta,
            }).execute()

        await run_manager.sync_restored_state(
            project_id,
            generated_files=target_files,
            react_code=target_code,
            generated_dependencies=target_deps,
            blueprint=target_bp,
            routes=target_routes,
            screenshot_url=target_screenshot,
        )
        background_tasks.add_task(
            _sync_restored_storage_bg,
            project_id,
            target_files,
            target_code,
            target_screenshot,
        )

        return {
            "project_id": project_id,
            "mode": "restored_before",
            "restored_from_version": restored_from_v,
            "restored_from_turn_id": state_before_target["turn_id"],
            "generated_files": target_files,
            "react_code": target_code,
            "generated_dependencies": target_deps,
            "routes": target_routes,
            "screenshot_url": target_screenshot,
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"[PrepareEdit] Failed to prepare edit for {project_id}/{target_turn_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to revert for edit: {str(e)}")