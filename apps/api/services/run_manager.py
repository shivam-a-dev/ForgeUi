import os
import re
import shutil
import subprocess
import tempfile
import threading
import asyncio
import base64
import json
import time
import uuid
import traceback
from dataclasses import dataclass, field
from typing import AsyncGenerator
from config import get_settings
from models import fast_model, set_model_tier, reset_model_tier
from schemas import ProjectContext
from supabase import create_client
from langgraph.types import Command
from utils.project_title import derive_fallback_title, extract_llm_text, is_placeholder_title

settings = get_settings()
supabase = create_client(settings.supabase_url, settings.supabase_secret_key.get_secret_value())


def _cleanup_project_output_dir(project_id: str) -> None:
    """Safely removes ONLY this project's isolated output/<safe_pid> directory (never global output/)."""
    safe_pid = re.sub(r"[^a-zA-Z0-9_-]+", "", str(project_id or "default"))[:24] or "default"
    project_output_dir = os.path.join("output", safe_pid)
    if os.path.exists(project_output_dir):
        try:
            shutil.rmtree(project_output_dir, ignore_errors=True)
            print(f"[RunManager] Cleaned up isolated '{project_output_dir}' directory for project {project_id}")
        except Exception as clean_err:
            print(f"[RunManager] Warning cleaning isolated output directory {project_output_dir}: {clean_err}")


def _compress_image_for_vision(img_bytes: bytes, mime_type: str, max_dim: int = 1280) -> tuple[bytes, str]:
    """
    Downscales large uploaded screenshots (>1280px or >120KB) to JPEG quality 82 so multimodal
    vision calls don't burn 8k-12k prompt tokens on raw 4K retina PNGs.
    """
    if not img_bytes or mime_type in ("image/svg+xml", "image/gif") or len(img_bytes) < 120_000:
        return img_bytes, mime_type

    # 1. Try Pillow if installed
    try:
        from io import BytesIO
        from PIL import Image

        with Image.open(BytesIO(img_bytes)) as im:
            im.thumbnail((max_dim, max_dim))
            if im.mode in ("RGBA", "P", "LA"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")
            out = BytesIO()
            im.save(out, format="JPEG", quality=82, optimize=True)
            compressed = out.getvalue()
            if compressed and len(compressed) < len(img_bytes):
                return compressed, "image/jpeg"
    except Exception:
        pass

    # 2. Fallback: macOS built-in `sips` (zero extra Python dependencies)
    sips_bin = shutil.which("sips")
    if sips_bin:
        in_path = None
        out_path = None
        try:
            ext = ".png" if "png" in mime_type else (".webp" if "webp" in mime_type else ".jpg")
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf_in:
                tf_in.write(img_bytes)
                in_path = tf_in.name
            out_path = in_path + ".compressed.jpg"
            proc = subprocess.run(
                [sips_bin, "-Z", str(max_dim), "-s", "format", "jpeg", "-s", "formatOptions", "82", in_path, "--out", out_path],
                capture_output=True,
                timeout=10,
            )
            if proc.returncode == 0 and os.path.exists(out_path):
                with open(out_path, "rb") as f:
                    compressed = f.read()
                if compressed and len(compressed) < len(img_bytes):
                    return compressed, "image/jpeg"
        except Exception:
            pass
        finally:
            for p in (in_path, out_path):
                if p and os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    return img_bytes, mime_type


@dataclass
class ActiveRun:
    project_id: str
    user_request: str
    model_tier: str = "free"
    owner_user_id: str | None = None
    is_unlimited: bool = False
    quota_charged: bool = False
    thread_id: str | None = None
    turn_id: str | None = None
    task: asyncio.Task | None = None
    events: list[dict] = field(default_factory=list)
    listeners: set[asyncio.Queue] = field(default_factory=set)
    status: str = "working"  # "working" | "awaiting_input" | "completed" | "error" | "stopped"
    clarification: dict | None = None
    created_at: float = field(default_factory=time.time)
    last_activity_at: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    completed_at: float | None = None
    final_react_code: str | None = None
    final_generated_files: dict | None = None
    final_generated_dependencies: dict | None = None
    final_generated_assets: list[dict] = field(default_factory=list)
    final_usage_stats: dict | None = None
    final_blueprint: dict | None = None
    last_completed_stage: str = "none"  # "none" | "planned" | "assets_ready" | "built" | "verified"
    failed_node: str | None = None
    active_node: str | None = None
    final_routes: list[dict] = field(default_factory=list)
    final_screenshot_url: str | None = None
    final_render_error: str | None = None
    final_summary_msg: str | None = None
    final_suggestions: list[str] = field(default_factory=list)
    error_msg: str | None = None
    used_fallback_title: bool = False


class RunManager:
    """
    Manages decoupled background execution of LangGraph generation tasks.
    Allows clients to disconnect, switch chats, or reload without cancelling
    the execution or losing progress.
    """

    def __init__(self):
        self._runs: dict[str, ActiveRun] = {}
        self._lock = asyncio.Lock()

    def is_running(self, project_id: str) -> bool:
        run = self._runs.get(project_id)
        if not run:
            return False
        if run.status == "awaiting_input":
            return True
        return run.status == "working" and run.task is not None and not run.task.done()

    def is_run_cancelled(self, project_id: str) -> bool:
        """Thread-safe cooperative cancellation check polled by sync worker threads (e.g. builder_agent)."""
        run = self._runs.get(project_id)
        if not run:
            return False
        return run.cancel_event.is_set() or run.status in ("stopped", "error")

    async def stop_run(self, project_id: str) -> bool:
        """
        Immediately cancels an active generation run for a project.
        """
        async with self._lock:
            run = self._runs.get(project_id)
            if not run or not self.is_running(project_id):
                return False
            run.status = "stopped"
            run.cancel_event.set()
            if run.task and not run.task.done():
                run.task.cancel()
            return True

    async def sync_restored_state(
        self,
        project_id: str,
        *,
        generated_files: dict | None,
        react_code: str | None,
        generated_dependencies: dict | None,
        blueprint: dict | None,
        routes: list[dict] | None,
        screenshot_url: str | None,
    ) -> None:
        """
        Synchronize in-memory cached artifacts after a non-destructive version restore
        so the very next follow-up prompt builds cleanly on top of the restored snapshot.
        """
        async with self._lock:
            run = self._runs.get(project_id)
            if not run:
                return
            run.final_generated_files = generated_files
            run.final_react_code = react_code
            run.final_generated_dependencies = generated_dependencies or {}
            run.final_blueprint = blueprint
            run.final_routes = routes or []
            run.final_screenshot_url = screenshot_url
            run.final_render_error = None
            run.last_completed_stage = "verified" if generated_files else "none"
            run.failed_node = None
            run.active_node = None

    def get_run_state(self, project_id: str) -> dict | None:
        run = self._runs.get(project_id)
        if not run:
            return None
        return {
            "project_id": run.project_id,
            "status": run.status,
            "user_request": run.user_request,
            "events_count": len(run.events),
            "is_running": self.is_running(project_id),
            "clarification": run.clarification,
            "created_at": run.created_at,
            "completed_at": run.completed_at,
            "screenshot_url": run.final_screenshot_url,
            "react_code": run.final_react_code,
            "summary_message": run.final_summary_msg,
            "suggestions": run.final_suggestions,
            "routes": run.final_routes or (run.final_blueprint.get("routes") if run.final_blueprint else []),
            "error": run.error_msg,
        }

    async def _record_successful_build_if_applicable(self, run: ActiveRun, is_blocked: bool = False) -> None:
        """
        Increments `profiles.builds_used` by 1 ONLY for non-unlimited Standard accounts
        when a run finishes cleanly with generated UI and zero compile/render error.
        Failed runs, stopped runs, guardrail blocks, and Undo/Restore never consume a credit.
        """
        if (
            not run.owner_user_id
            or run.is_unlimited
            or run.quota_charged
            or is_blocked
            or run.final_render_error
            or not (run.final_generated_files or run.final_react_code)
        ):
            return
        try:
            await asyncio.to_thread(
                lambda: supabase.rpc("increment_builds_used", {"p_user_id": run.owner_user_id}).execute()
            )
            run.quota_charged = True
            from api.auth import invalidate_auth_cache
            invalidate_auth_cache()
            print(f"[RunManager] Recorded 1 successful Beta build for user {run.owner_user_id}")
        except Exception as quota_err:
            print(f"[RunManager] Warning incrementing builds_used for {run.owner_user_id}: {quota_err}")

    async def start_run(
        self,
        project_id: str,
        user_request: str,
        user_prompt: str,
        attached_files: list[str],
        mode: str,
        turn_id: str | None = None,
        preferred_theme: str | None = None,
        include_theme_toggle: bool | None = None,
        model_tier: str = "free",
        owner_user_id: str | None = None,
        is_unlimited: bool = False,
    ) -> ActiveRun:
        async with self._lock:
            # If an existing run is still active, return it so late subscribers attach to it
            existing_run = self._runs.get(project_id)
            if existing_run and self.is_running(project_id):
                print(f"[RunManager] Run for project {project_id} is already in progress. Attaching to existing run.")
                return existing_run

            thread_id = f"thread-{project_id}-{uuid.uuid4().hex[:8]}"
            normalized_tier = "pro" if model_tier == "pro" else "free"
            run = ActiveRun(
                project_id=project_id,
                user_request=user_request,
                model_tier=normalized_tier,
                owner_user_id=owner_user_id,
                is_unlimited=is_unlimited,
                thread_id=thread_id,
                turn_id=turn_id,
                status="working",
            )
            self._runs[project_id] = run

            # Launch detached background task with exception callback
            task = asyncio.create_task(
                self._execute_pipeline(
                    run, user_request, user_prompt, attached_files, mode, turn_id, preferred_theme, include_theme_toggle
                )
            )

            def _handle_task_done(t: asyncio.Task):
                if not t.cancelled() and t.exception():
                    exc = t.exception()
                    print(f"[RunManager] FATAL: Unhandled exception in background task for project {project_id}: {exc}")
                    traceback.print_exception(type(exc), exc, exc.__traceback__)
                    run.status = "error"
                    run.error_msg = str(exc)
                    self._broadcast(run, {
                        "event": "graph_update",
                        "data": json.dumps({"node": "error", "status": "error", "message": f"Pipeline failed: {exc}"})
                    })
                    self._broadcast(run, {"event": "error", "data": json.dumps({"message": str(exc)})})

            task.add_done_callback(_handle_task_done)
            run.task = task
            return run

    async def _auto_title_project(
        self,
        run: ActiveRun,
        raw_user_request: str,
        user_prompt: str,
        attached_files: list[str],
    ) -> None:
        """Non-blocking background coroutine: titles a 'New Project' concurrently with graph execution."""
        project_id = run.project_id
        try:
            proj_record = await asyncio.to_thread(
                lambda: supabase.table("projects").select("title").eq("id", project_id).execute()
            )
            current_title = proj_record.data[0].get("title") if proj_record.data else ""
            if not is_placeholder_title(current_title):
                return

            title_input = user_prompt if len(raw_user_request.split()) < 3 and attached_files else raw_user_request
            title_prompt = (
                f"Create a 3-4 word title for a project based on this prompt: {title_input}. "
                f"Reply with ONLY the plain title without markdown, quotes, or asterisks."
            )
            clean_title = ""
            try:
                title_response = await asyncio.wait_for(
                    fast_model.ainvoke([{"role": "user", "content": title_prompt}]),
                    timeout=10.0,
                )
                clean_title = extract_llm_text(title_response.content)
            except Exception as title_err:
                print(f"[RunManager] Async title generation timed out or failed: {title_err}")

            if is_placeholder_title(clean_title):
                clean_title = derive_fallback_title(raw_user_request)
                run.used_fallback_title = True

            await asyncio.to_thread(
                lambda: supabase.table("projects")
                .update({"title": clean_title, "updated_at": "NOW()"})
                .eq("id", project_id)
                .execute()
            )
            self._broadcast(run, {"event": "title_update", "data": json.dumps({"title": clean_title})})
        except Exception as e:
            print(f"[RunManager] Title check failed: {e}")

    async def _sync_title_from_blueprint(self, run: ActiveRun) -> None:
        """Upgrades placeholder or fallback prompt titles to the synthesized blueprint.app_name without blocking the event loop."""
        project_id = run.project_id
        try:
            bp_app_name = (run.final_blueprint or {}).get("app_name", "").strip() if isinstance(run.final_blueprint, dict) else ""
            if not bp_app_name or bp_app_name.lower() == "forgeui" or is_placeholder_title(bp_app_name):
                return

            proj_record = await asyncio.to_thread(
                lambda: supabase.table("projects").select("title").eq("id", project_id).execute()
            )
            curr_t = proj_record.data[0].get("title") if proj_record.data else ""
            if is_placeholder_title(curr_t) or run.used_fallback_title:
                await asyncio.to_thread(
                    lambda: supabase.table("projects")
                    .update({"title": bp_app_name, "updated_at": "NOW()"})
                    .eq("id", project_id)
                    .execute()
                )
                run.used_fallback_title = False
                self._broadcast(run, {"event": "title_update", "data": json.dumps({"title": bp_app_name})})
        except Exception as bp_title_err:
            print(f"[RunManager] Notice: Blueprint title sync skipped: {bp_title_err}")

    def _broadcast(self, run: ActiveRun, sse_event: dict):
        """Append to buffer and push to all current listener queues."""
        run.last_activity_at = time.time()
        run.events.append(sse_event)
        for q in list(run.listeners):
            try:
                q.put_nowait(sse_event)
            except Exception as e:
                print(f"[RunManager] Failed to put event into listener queue: {e}")

    def broadcast_browser_frame(self, project_id: str, frame_b64: str, action: str | None = None):
        """Broadcast live CDP screencast frame to active listeners for a project."""
        run = self._runs.get(project_id)
        if not run:
            return
        run.last_activity_at = time.time()
        if not run.listeners:
            return
        sse_data = {
            "node": "render_ui",
            "type": "browser_frame",
            "browser_frame": f"data:image/jpeg;base64,{frame_b64}",
            "action": action,
            "status": "working"
        }
        sse_event = {
            "event": "browser_frame",
            "data": json.dumps(sse_data)
        }
        for q in list(run.listeners):
            try:
                q.put_nowait(sse_event)
            except Exception:
                pass

    def broadcast_node_progress(self, project_id: str | None, node: str, message: str):
        """Broadcast ephemeral live progress for a long-running node (e.g. file-by-file codegen streaming)."""
        if not project_id:
            return
        run = self._runs.get(project_id)
        if not run:
            return
        run.last_activity_at = time.time()
        if not run.listeners:
            return
        sse_event = {
            "event": "graph_update",
            "data": json.dumps({
                "node": node,
                "status": "working",
                "message": message,
            }),
        }
        for q in list(run.listeners):
            try:
                q.put_nowait(sse_event)
            except Exception:
                pass

    async def _stream_graph_execution(
        self,
        run: ActiveRun,
        inputs: dict | Command,
        config: dict,
        context: ProjectContext,
        completed_steps: list[dict],
        turn_id: str | None = None,
    ) -> tuple[bool, bool, str | None]:
        """
        Executes graph_app.astream and broadcasts SSE events.
        Returns: (is_interrupted, is_blocked, blocked_reason)
        """
        from graph import get_graph
        graph_app = await get_graph()
        max_connection_retries = 2
        is_blocked = False
        blocked_reason = None

        IDLE_INACTIVITY_TIMEOUT_SECONDS = 180.0  # Fail if zero progress/heartbeats for 3 minutes
        MAX_NODE_WALL_SECONDS = 360.0            # Hard absolute ceiling for any single node (6 minutes)

        for attempt in range(max_connection_retries):
            try:
                stream_iter = graph_app.astream(inputs, config, context=context, stream_mode="updates").__aiter__()
                while True:
                    node_wait_start = time.time()
                    run.last_activity_at = node_wait_start
                    next_task = asyncio.create_task(stream_iter.__anext__())
                    try:
                        while not next_task.done():
                            done, _ = await asyncio.wait({next_task}, timeout=10.0)
                            if done:
                                break
                            now = time.time()
                            idle_s = now - run.last_activity_at
                            wall_s = now - node_wait_start
                            if idle_s >= IDLE_INACTIVITY_TIMEOUT_SECONDS or wall_s >= MAX_NODE_WALL_SECONDS:
                                run.cancel_event.set()
                                next_task.cancel()
                                raise TimeoutError(
                                    "Generation timed out waiting for the AI model to respond. Please click Retry."
                                )
                        event = next_task.result()
                    except StopAsyncIteration:
                        break
                    except asyncio.CancelledError:
                        run.cancel_event.set()
                        next_task.cancel()
                        raise
                    # 1. Handle LangGraph interrupt for human-in-the-loop clarification
                    if "__interrupt__" in event:
                        interrupt_tuple = event["__interrupt__"]
                        interrupt_val = interrupt_tuple[0].value if interrupt_tuple else {}
                        print(f"[RunManager] Graph interrupted for clarification: {interrupt_val}")

                        run.status = "awaiting_input"
                        run.clarification = interrupt_val

                        sse_data = {
                            "node": "clarify",
                            "status": "awaiting_input",
                            "message": interrupt_val.get("question", "Clarification requested"),
                            "clarification": interrupt_val,
                        }
                        self._broadcast(run, {"event": "clarification_needed", "data": json.dumps(sse_data)})
                        self._broadcast(run, {"event": "graph_update", "data": json.dumps(sse_data)})

                        # Record clarification question in messages table
                        try:
                            supabase.table("messages").insert({
                                "project_id": run.project_id,
                                "role": "assistant",
                                "content": interrupt_val.get("question", "Clarification requested"),
                                "metadata": {
                                    "type": "clarification",
                                    "clarification": interrupt_val,
                                    "status": "awaiting_input",
                                    "turn_id": turn_id or run.turn_id,
                                    "thread_id": config.get("configurable", {}).get("thread_id"),
                                }
                            }).execute()
                        except Exception as db_err:
                            print(f"[RunManager] Failed to persist clarification message: {db_err}")

                        return True, False, None

                    # 2. Handle normal node outputs
                    for node_name, node_output in event.items():
                        if not node_output or node_name in ("guardrail", "clarify_input"):
                            continue

                        sse_data = {
                            "node": node_name,
                            "status": node_output.get("status"),
                            "message": "",
                        }

                        if node_name == "clarify":
                            sse_data["message"] = "Scope requirements analyzed."
                            sse_data["status"] = "completed"
                        elif node_name == "router":
                            scope = node_output.get("scope", "scaffold")
                            img_intent = node_output.get("image_intent")
                            restore_v = node_output.get("restore_version")
                            if node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                            if restore_v:
                                mode_label = "full revert" if node_output.get("restore_mode") == "full_revert" else "restoring lost content into current design"
                                sse_data["message"] = f"Identified restore request from v{restore_v} ({mode_label})."
                            elif img_intent == "bug_report":
                                sse_data["message"] = "Identified visual bug report from screenshot. Applying surgical patch."
                            elif img_intent == "design_reference":
                                sse_data["message"] = "Identified design reference from screenshot. Adapting styles additively."
                            elif scope == "patch":
                                sse_data["message"] = "Identified surgical patch modification."
                            elif scope == "evolve":
                                sse_data["message"] = "Identified feature architecture extension."
                            elif scope == "vision_replicate":
                                sse_data["message"] = "Identified vision-to-code replication request."
                            else:
                                sse_data["message"] = "Identified new project architecture request."
                            sse_data["status"] = "completed"
                        elif node_name == "patch":
                            affected = node_output.get("affected_files") or []
                            plan_tasks = node_output.get("plan") or []
                            summary = (plan_tasks[0].get("title") if plan_tasks else "") or f"Targeted update across {len(affected)} file(s)"
                            sse_data["message"] = f"Patch Plan: {summary}."
                            sse_data["status"] = "completed"
                            if node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                        elif node_name == "evolve":
                            delta_plan = node_output.get("delta_plan") or {}
                            affected = node_output.get("affected_files") or []
                            plan_tasks = node_output.get("plan") or []
                            summary = delta_plan.get("feature_summary") or "Architecture plan evolved"
                            task_count = len(plan_tasks)
                            task_text = f" ({task_count} task{'s' if task_count != 1 else ''})" if task_count else ""
                            sse_data["message"] = f"Evolution Plan: {summary}{task_text} across {len(affected)} files."
                            sse_data["status"] = "completed"
                            if node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                        elif node_name == "planner":
                            plan_tasks = node_output.get("plan") or []
                            if plan_tasks:
                                sse_data["message"] = f"Planner created {len(plan_tasks)} specialist tasks."
                            else:
                                sse_data["message"] = "Layout & architecture plan ready."
                            sse_data["status"] = "completed"
                            if node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                        elif node_name == "worker":
                            results = node_output.get("worker_results", [])
                            if results:
                                r = results[0]
                                agent_name = r.get("agent", "worker").replace("_", " ").title()
                                sse_data["message"] = f"{agent_name}: {r.get('title', 'Task completed')}"
                            else:
                                sse_data["message"] = "Worker task completed."
                            sse_data["status"] = "completed"
                        elif node_name == "synthesize":
                            sse_data["message"] = "Blueprint synthesized."
                            sse_data["status"] = "completed"
                            run.last_completed_stage = "planned"
                            run.active_node = "generate_logo"
                            if node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                            routes = node_output.get("routes") or (node_output.get("blueprint") or {}).get("routes")
                            if routes:
                                run.final_routes = routes
                                sse_data["routes"] = routes
                        elif node_name == "generate_logo":
                            logo_url = node_output.get("logo_url")
                            bp = node_output.get("blueprint") or {}
                            app_name = bp.get("app_name", "brand")
                            if logo_url:
                                sse_data["message"] = f"Added brand logo & assets for {app_name}."
                            else:
                                sse_data["message"] = f"Brand identity established for {app_name}."
                            sse_data["status"] = "completed"
                            run.last_completed_stage = "assets_ready"
                            if node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                            if node_output.get("generated_assets"):
                                run.final_generated_assets = list(node_output.get("generated_assets") or [])
                            completed_steps.append(sse_data)
                            self._broadcast(run, {"event": "graph_update", "data": json.dumps(sse_data)})
                            # Immediately surface that codegen / builder_agent has started
                            use_agent_mode = os.getenv("FORGE_AGENT_MODE", "true").strip().lower() not in ("0", "false", "no", "off")
                            run.active_node = "builder_agent" if use_agent_mode else "generate_code"
                            codegen_start = {
                                "node": run.active_node,
                                "status": "working",
                                "message": "Generating multi-page React application...",
                            }
                            self._broadcast(run, {"event": "graph_update", "data": json.dumps(codegen_start)})
                            continue
                        elif node_name == "generate_code":
                            generated_files = node_output.get("generated_files") or {}
                            file_count = len(generated_files)
                            total_chars = sum(len(c) for c in generated_files.values())
                            sse_data["message"] = f"Generated {file_count} files ({total_chars} chars)."
                            sse_data["status"] = "completed"
                            sse_data["react_code"] = node_output.get("react_code")
                            sse_data["generated_files"] = generated_files
                            sse_data["generated_dependencies"] = node_output.get("generated_dependencies") or {}
                            run.final_react_code = node_output.get("react_code")
                            run.final_generated_files = generated_files
                            run.final_generated_dependencies = node_output.get("generated_dependencies") or {}
                            routes = node_output.get("routes") or (node_output.get("blueprint") or {}).get("routes")
                            if routes:
                                run.final_routes = routes
                                sse_data["routes"] = routes
                            if not run.final_blueprint and node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                        elif node_name == "render_ui":
                            active_render_err = node_output.get("render_error")
                            run.final_render_error = active_render_err
                            run.active_node = "visual_critic"
                            sse_data["message"] = "Render check detected runtime error; preparing repair." if active_render_err else "Screenshot captured."
                            sse_data["status"] = "completed"
                            url = node_output.get("screenshot_url") or node_output.get("screenshot_path")
                            if node_output.get("screenshot_url"):
                                run.final_screenshot_url = node_output.get("screenshot_url")
                            sse_data["screenshot_url"] = url
                        elif node_name == "syntax_fixer":
                            if node_output.get("generated_files"):
                                sse_data["message"] = "Patched syntax error surgically."
                                run.final_generated_files = node_output.get("generated_files")
                                sse_data["generated_files"] = node_output.get("generated_files")
                                run.final_render_error = node_output.get("render_error")
                            else:
                                sse_data["message"] = "Surgical syntax fix failed; escalating to regeneration."
                            sse_data["status"] = "completed"
                            if node_output.get("react_code"):
                                run.final_react_code = node_output.get("react_code")
                                sse_data["react_code"] = node_output.get("react_code")
                        elif node_name == "visual_refiner":
                            sse_data["message"] = "Refined visual aesthetics, layout, and responsive styling."
                            sse_data["status"] = "completed"
                            if node_output.get("generated_files"):
                                run.final_generated_files = node_output.get("generated_files")
                                sse_data["generated_files"] = node_output.get("generated_files")
                            if node_output.get("react_code"):
                                run.final_react_code = node_output.get("react_code")
                                sse_data["react_code"] = node_output.get("react_code")
                        elif node_name == "visual_critic":
                            critique = node_output.get("critique", {}) or {}
                            is_approved = critique.get("is_approved", False)
                            node_status = node_output.get("status")
                            if node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                            if node_output.get("generated_files"):
                                run.final_generated_files = node_output.get("generated_files")
                                sse_data["generated_files"] = node_output.get("generated_files")
                            if node_output.get("react_code"):
                                run.final_react_code = node_output.get("react_code")
                                sse_data["react_code"] = node_output.get("react_code")
                            if "render_error" in node_output:
                                run.final_render_error = node_output.get("render_error")
                            stepper_msg = critique.get("stepper_message")
                            stepper_status = critique.get("stepper_status")
                            if is_approved:
                                run.last_completed_stage = "verified"
                                run.failed_node = None
                            elif node_status == "completed":
                                if run.final_generated_files:
                                    run.last_completed_stage = "built"
                                    run.failed_node = None
                                else:
                                    run.failed_node = "builder_agent"
                            if stepper_msg:
                                sse_data["message"] = stepper_msg
                                sse_data["status"] = stepper_status or ("completed" if node_status == "completed" else "repairing")
                            elif is_approved:
                                sse_data["message"] = "Design verified across all routes and viewports."
                                sse_data["status"] = "completed"
                            elif node_status == "completed":
                                sse_data["message"] = "Visual verification complete — prototype ready for preview."
                                sse_data["status"] = "completed"
                            else:
                                sse_data["message"] = "Refining visual layout and interactive details..."
                                sse_data["status"] = "repairing"
                                run.active_node = "builder_agent"
                        elif node_name == "blueprint_setup":
                            bp = node_output.get("blueprint") or {}
                            app_name = bp.get("app_name") or "Application"
                            sse_data["message"] = f"Architecture & brand identity ready for {app_name}."
                            sse_data["status"] = "completed"
                            if bp:
                                run.final_blueprint = bp
                            routes = bp.get("routes")
                            if routes:
                                run.final_routes = routes
                                sse_data["routes"] = routes
                            completed_steps.append(sse_data)
                            self._broadcast(run, {"event": "graph_update", "data": json.dumps(sse_data)})
                            self._broadcast(run, {
                                "event": "graph_update",
                                "data": json.dumps({
                                    "node": "builder_agent",
                                    "status": "working",
                                    "message": "Building & verifying interface in live browser...",
                                }),
                            })
                            continue
                        elif node_name == "builder_agent":
                            generated_files = node_output.get("generated_files") or {}
                            file_count = len(generated_files)
                            critique = node_output.get("critique") or {}
                            summary_info = node_output.get("summary") or {}
                            if node_output.get("blueprint"):
                                run.final_blueprint = node_output.get("blueprint")
                            routes = node_output.get("routes") or (node_output.get("blueprint") or {}).get("routes")
                            if routes:
                                run.final_routes = routes
                                sse_data["routes"] = routes
                            if node_output.get("generated_assets"):
                                run.final_generated_assets = list(node_output.get("generated_assets") or [])
                            if node_output.get("usage_stats"):
                                new_u = dict(node_output.get("usage_stats") or {})
                                if run.final_usage_stats:
                                    prev_u = run.final_usage_stats
                                    tot_in = int(prev_u.get("input_tokens") or 0) + int(new_u.get("input_tokens") or 0)
                                    tot_cached = int(prev_u.get("cached_tokens") or 0) + int(new_u.get("cached_tokens") or 0)
                                    run.final_usage_stats = {
                                        "mode": prev_u.get("mode") or new_u.get("mode"),
                                        "models_used": list(dict.fromkeys((prev_u.get("models_used") or []) + (new_u.get("models_used") or []))),
                                        "turns": int(prev_u.get("turns") or 0) + int(new_u.get("turns") or 0),
                                        "input_tokens": tot_in,
                                        "cached_tokens": tot_cached,
                                        "cache_creation_tokens": int(prev_u.get("cache_creation_tokens") or 0) + int(new_u.get("cache_creation_tokens") or 0),
                                        "output_tokens": int(prev_u.get("output_tokens") or 0) + int(new_u.get("output_tokens") or 0),
                                        "cache_hit_pct": round((tot_cached / tot_in) * 100.0, 1) if tot_in > 0 else 0.0,
                                        "edit_exact": int(prev_u.get("edit_exact") or 0) + int(new_u.get("edit_exact") or 0),
                                        "edit_whitespace_fallback": int(prev_u.get("edit_whitespace_fallback") or 0) + int(new_u.get("edit_whitespace_fallback") or 0),
                                        "edit_miss": int(prev_u.get("edit_miss") or 0) + int(new_u.get("edit_miss") or 0),
                                        "read_dedup_hits": int(prev_u.get("read_dedup_hits") or 0) + int(new_u.get("read_dedup_hits") or 0),
                                        "duration_s": round(float(prev_u.get("duration_s") or 0) + float(new_u.get("duration_s") or 0), 2),
                                        "per_turn": (prev_u.get("per_turn") or []) + (new_u.get("per_turn") or []),
                                    }
                                else:
                                    run.final_usage_stats = new_u
                            if generated_files:
                                run.final_generated_files = generated_files
                                run.final_react_code = node_output.get("react_code")
                                run.final_generated_dependencies = node_output.get("generated_dependencies") or {}
                                run.last_completed_stage = "built"
                                run.failed_node = None
                            else:
                                run.failed_node = "builder_agent"
                            run.final_render_error = node_output.get("render_error")
                            if summary_info.get("message"):
                                run.final_summary_msg = summary_info.get("message")
                            if summary_info.get("suggestions"):
                                run.final_suggestions = summary_info.get("suggestions") or []

                            sse_data["message"] = critique.get("stepper_message") or (
                                f"Built & compiled {file_count} files." if file_count > 0 else "Build incomplete — handing off for recovery."
                            )
                            sse_data["status"] = "completed" if file_count > 0 else "warning"
                            sse_data["react_code"] = run.final_react_code
                            sse_data["generated_files"] = run.final_generated_files or {}
                            sse_data["generated_dependencies"] = run.final_generated_dependencies or {}
                            if node_output.get("screenshot_url"):
                                run.final_screenshot_url = node_output.get("screenshot_url")
                                sse_data["screenshot_url"] = node_output.get("screenshot_url")
                            completed_steps.append(sse_data)
                            self._broadcast(run, {"event": "graph_update", "data": json.dumps(sse_data)})
                            run.active_node = "render_ui"
                            self._broadcast(run, {
                                "event": "graph_update",
                                "data": json.dumps({
                                    "node": "render_ui",
                                    "status": "working",
                                    "message": "Running multi-route browser & adversarial visual critic audit...",
                                }),
                            })
                            continue
                        elif node_name == "summary":
                            summary_info = node_output.get("summary", {})
                            run.final_summary_msg = summary_info.get("message", "Prototype complete.")
                            run.final_suggestions = summary_info.get("suggestions", [])
                            sse_data["message"] = run.final_summary_msg
                            sse_data["suggestions"] = run.final_suggestions
                            sse_data["status"] = "completed"
                        elif node_name == "blocked":
                            is_blocked = True
                            raw_reason = node_output.get("blocked_reason") or "I specialize in designing and building UI prototypes. What would you like to create?"
                            cleaned_reason = raw_reason
                            if cleaned_reason.lower().startswith("request blocked:"):
                                cleaned_reason = cleaned_reason[len("request blocked:"):].strip()
                            elif cleaned_reason.lower().startswith("request blocked"):
                                cleaned_reason = cleaned_reason[len("request blocked"):].lstrip(": ").strip()

                            blocked_reason = cleaned_reason
                            sse_data["message"] = blocked_reason
                            sse_data["status"] = "blocked"
                            if "custom logos are coming" in cleaned_reason.lower():
                                run.final_suggestions = [
                                    "Change the color theme",
                                    "Add a new page",
                                    "Adjust the layout",
                                ]
                            if not run.final_suggestions:
                                run.final_suggestions = [
                                    "Create a web application",
                                    "Build a modern dashboard",
                                    "Design a landing page",
                                ]
                            sse_data["suggestions"] = run.final_suggestions

                        if node_name not in ["summary", "blocked"]:
                            completed_steps.append(sse_data)

                        self._broadcast(run, {"event": "graph_update", "data": json.dumps(sse_data)})

                return False, is_blocked, blocked_reason
            except Exception as stream_err:
                err_str = str(stream_err).lower()
                is_conn_error = any(k in err_str for k in ["consuming input failed", "ssl syscall", "operation timed out", "closed connection", "broken pipe", "connection dropped"])
                if is_conn_error and attempt < max_connection_retries - 1:
                    print(f"[RunManager] Transient connection drop on attempt {attempt + 1}: {stream_err}. Resetting pool and retrying...")
                    try:
                        from graph import reset_graph_pool
                        await reset_graph_pool()
                        graph_app = await get_graph()
                    except Exception as reset_err:
                        print(f"[RunManager] Pool reset error: {reset_err}")
                    continue
                raise stream_err
        return False, is_blocked, blocked_reason

    async def _execute_pipeline(
        self,
        run: ActiveRun,
        raw_user_request: str,
        user_prompt: str,
        attached_files: list[str],
        mode: str,
        turn_id: str | None = None,
        preferred_theme: str | None = None,
        include_theme_toggle: bool | None = None,
    ):
        project_id = run.project_id
        completed_steps: list[dict] = []
        is_blocked = False
        blocked_reason = None
        tier_token = set_model_tier(run.model_tier)

        try:
            run_uid = uuid.uuid4().hex[:8]
            print(f"[RunManager] >>> Starting execution pipeline for project {project_id} (run={run_uid}, mode={mode}, tier={run.model_tier})")

            # If retrying after a failure, clean up the previous failed turn records to avoid duplicates
            try:
                recent_msgs = (
                    supabase.table("messages")
                    .select("id, role, content, metadata")
                    .eq("project_id", project_id)
                    .order("created_at", desc=True)
                    .limit(2)
                    .execute()
                )
                if recent_msgs.data and len(recent_msgs.data) >= 1:
                    last_msg = recent_msgs.data[0]
                    is_last_failed = (
                        last_msg.get("role") == "assistant"
                        and (
                            last_msg.get("metadata", {}).get("status") == "error"
                            or str(last_msg.get("content", "")).lower().startswith("generation failed")
                            or bool(last_msg.get("metadata", {}).get("error"))
                        )
                    )
                    if is_last_failed:
                        supabase.table("messages").delete().eq("id", last_msg["id"]).execute()
                        if len(recent_msgs.data) >= 2:
                            prev_user_msg = recent_msgs.data[1]
                            if (
                                prev_user_msg.get("role") == "user"
                                and prev_user_msg.get("content", "").strip() == raw_user_request.strip()
                            ):
                                supabase.table("messages").delete().eq("id", prev_user_msg["id"]).execute()
                        print(f"[RunManager] Cleaned up previous failed turn records for project {project_id}")
            except Exception as cleanup_err:
                print(f"[RunManager] Notice: Could not clean up previous failed turn: {cleanup_err}")

            thread_id = run.thread_id or f"thread-{project_id}-{run_uid}"
            run.thread_id = thread_id
            config = {
                "configurable": {
                    "project_id": project_id,
                    "thread_id": thread_id,
                }
            }
            # Extract and download any attached image files (for vision) and .txt/.md text attachments (e.g. pasted-text-*.txt)
            attached_images = []
            attached_text_snippets = []
            image_extensions = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp')
            text_extensions = ('.txt', '.md')
            for fname in (attached_files or []):
                if fname.lower().endswith(image_extensions):
                    try:
                        file_path = f"projects/{project_id}/{fname}"
                        img_bytes = supabase.storage.from_(settings.supabase_bucket).download(file_path)
                        if img_bytes:
                            mime_type = "image/png"
                            if fname.lower().endswith(('.jpg', '.jpeg')):
                                mime_type = "image/jpeg"
                            elif fname.lower().endswith('.webp'):
                                mime_type = "image/webp"
                            elif fname.lower().endswith('.gif'):
                                mime_type = "image/gif"
                            elif fname.lower().endswith('.svg'):
                                mime_type = "image/svg+xml"

                            orig_size = len(img_bytes)
                            img_bytes, mime_type = _compress_image_for_vision(img_bytes, mime_type)
                            b64_data = base64.b64encode(img_bytes).decode("utf-8")

                            attached_images.append({
                                "filename": fname,
                                "b64": b64_data,
                                "mime_type": mime_type
                            })
                            if len(img_bytes) < orig_size:
                                print(f"[RunManager] Loaded & compressed attached image for vision: {fname} ({orig_size} -> {len(img_bytes)} bytes, {mime_type})")
                            else:
                                print(f"[RunManager] Loaded attached image for multimodal vision: {fname} ({len(img_bytes)} bytes)")
                    except Exception as img_err:
                        print(f"[RunManager] Could not download image {fname} from storage: {img_err}")
                elif fname.lower().endswith(text_extensions):
                    try:
                        file_path = f"projects/{project_id}/{fname}"
                        txt_bytes = supabase.storage.from_(settings.supabase_bucket).download(file_path)
                        if txt_bytes:
                            decoded = txt_bytes.decode("utf-8", errors="replace").strip()
                            if decoded:
                                clipped = decoded[:16000]
                                attached_text_snippets.append(f"--- Attached File: {fname} ---\n{clipped}")
                                print(f"[RunManager] Inlined attached text file '{fname}' ({len(clipped)} chars) into prompt context.")
                    except Exception as txt_err:
                        print(f"[RunManager] Could not download text attachment {fname} from storage: {txt_err}")

            if attached_text_snippets:
                joined_docs = "\n\n".join(attached_text_snippets)
                user_prompt = f"{user_prompt}\n\n{joined_docs}" if user_prompt else joined_docs

            # Capture any external design reference URLs mentioned in the prompt (or pasted .txt attachments) via headless Playwright
            # NOTE: In unified ReAct agent mode (`FORGE_AGENT_MODE=true`), skip this legacy pre-capture so `builder_agent`
            # drives its interactive `inspect_reference_url(actions=[...])` tool directly — avoiding duplicate Chromium
            # launches, extra legacy vision LLM calls, and misleading static DOM tokens.
            url_reference_warnings: list[str] = []
            url_visual_languages: list[str] = []
            extracted_motion_ir: dict | None = None
            agent_mode_enabled = os.getenv("FORGE_AGENT_MODE", "true").strip().lower() not in ("0", "false", "no", "off")
            if not agent_mode_enabled:
                try:
                    from services.url_reference import capture_url_design_reference, extract_reference_urls

                    url_scan_text = f"{raw_user_request}\n" + "\n".join(attached_text_snippets)
                    ref_urls = extract_reference_urls(url_scan_text)
                    req_lower_for_motion = url_scan_text.lower()
                    wants_deep_motion_agent = bool(
                        run.model_tier == "pro"
                        and any(
                            kw in req_lower_for_motion
                            for kw in ("scroll", "animat", "motion", "choreograph", "parallax", "sticky", "pin", "clone", "exact", "match")
                        )
                    )
                    for ref_url in ref_urls:
                        self._broadcast(run, {
                            "event": "graph_update",
                            "data": json.dumps({
                                "node": "url_reference",
                                "status": "working",
                                "message": (
                                    f"Running Pro Browser Motion Inspector on {ref_url}"
                                    if wants_deep_motion_agent
                                    else f"Inspecting design & scroll choreography from {ref_url}"
                                ),
                            }),
                        })
                        capture_res = await asyncio.to_thread(
                            capture_url_design_reference,
                            ref_url,
                            22000,
                            wants_deep_motion_agent,
                        )
                        if capture_res.get("status") == "ok" and capture_res.get("screenshot_bytes"):
                            raw_png = capture_res["screenshot_bytes"]
                            comp_bytes, comp_mime = _compress_image_for_vision(raw_png, "image/png")
                            domain = capture_res.get("domain", "reference")
                            attached_images.append({
                                "filename": f"url-reference-{domain}.jpg",
                                "b64": base64.b64encode(comp_bytes).decode("utf-8"),
                                "mime_type": comp_mime,
                                "source_url": ref_url,
                                "is_url_reference": True,
                            })
                            # Attach 6-frame Scroll Filmstrip when scroll choreography is present
                            sb_bytes = capture_res.get("storyboard_bytes")
                            motion_prof = capture_res.get("motion_profile") or {}
                            if capture_res.get("motion_ir") and not extracted_motion_ir:
                                extracted_motion_ir = capture_res["motion_ir"]
                            if sb_bytes and (motion_prof.get("has_scroll_choreography") or extracted_motion_ir):
                                attached_images.append({
                                    "filename": f"url-scroll-storyboard-{domain}.jpg",
                                    "b64": base64.b64encode(sb_bytes).decode("utf-8"),
                                    "mime_type": "image/jpeg",
                                    "source_url": ref_url,
                                    "is_url_reference": True,
                                    "is_scroll_storyboard": True,
                                })
                            if capture_res.get("reference_visual_language"):
                                url_visual_languages.append(capture_res["reference_visual_language"])
                            stage_cnt = len((extracted_motion_ir or {}).get("stages") or [])
                            motion_tag = (
                                f" + {stage_cnt}-stage MotionIR ({(extracted_motion_ir or {}).get('inspection_mode', 'dense')})"
                                if stage_cnt > 0
                                else ""
                            )
                            ok_evt = {
                                "node": "url_reference",
                                "status": "completed",
                                "message": f"Captured design reference from {domain} (screenshot + live tokens{motion_tag}).",
                            }
                            self._broadcast(run, {"event": "graph_update", "data": json.dumps(ok_evt)})
                            completed_steps.append(ok_evt)
                            print(f"[RunManager] Captured URL design reference from {domain} ({len(comp_bytes)} bytes)")
                        else:
                            warn_msg = capture_res.get("user_message") or f"Couldn't read design reference from {ref_url}. Please attach a screenshot instead."
                            url_reference_warnings.append(warn_msg)
                            warn_evt = {
                                "node": "url_reference",
                                "status": "warning",
                                "message": f"⚠️ {warn_msg}",
                            }
                            self._broadcast(run, {"event": "graph_update", "data": json.dumps(warn_evt)})
                            completed_steps.append(warn_evt)
                            print(f"[RunManager] URL design reference unavailable ({capture_res.get('reason_code')}): {warn_msg}")
                except Exception as url_err:
                    print(f"[RunManager] Notice: URL design reference extraction skipped: {url_err}")

            merged_url_visual_lang = "\n\n".join(url_visual_languages) if url_visual_languages else None

            # Retrieve previous code, multi-file state & durable stage cursor so follow-ups and retries resume cleanly
            existing_code = run.final_react_code
            existing_files = run.final_generated_files
            existing_deps = run.final_generated_dependencies
            existing_assets = list(run.final_generated_assets or [])
            existing_bp = run.final_blueprint
            existing_last_stage: str | None = None
            existing_failed_node: str | None = None
            saw_latest_cursor = False
            was_reset_baseline = False

            if not existing_code or not existing_files or not existing_bp or not existing_assets or not saw_latest_cursor:
                try:
                    prev_records = (
                        supabase.table("messages")
                        .select("metadata")
                        .eq("project_id", project_id)
                        .eq("role", "assistant")
                        .order("created_at", desc=True)
                        .limit(5)
                        .execute()
                    )
                    for pm in (prev_records.data or []):
                        pm_meta = pm.get("metadata") or {}
                        if pm_meta.get("type") == "reset_baseline":
                            # Editing the initial v1 prompt starts fresh from scratch while keeping old turns in history
                            was_reset_baseline = True
                            break
                        if not saw_latest_cursor:
                            saw_latest_cursor = True
                            if pm_meta.get("last_completed_stage"):
                                existing_last_stage = pm_meta.get("last_completed_stage")
                            existing_failed_node = pm_meta.get("failed_node")
                        if not existing_code and pm_meta.get("react_code"):
                            existing_code = pm_meta["react_code"]
                        if not existing_files and pm_meta.get("generated_files"):
                            existing_files = pm_meta["generated_files"]
                        if not existing_deps and pm_meta.get("generated_dependencies"):
                            existing_deps = pm_meta["generated_dependencies"]
                        if not existing_assets and pm_meta.get("generated_assets"):
                            existing_assets = list(pm_meta["generated_assets"])
                        if not existing_bp and pm_meta.get("blueprint"):
                            existing_bp = pm_meta["blueprint"]
                        if existing_code and existing_files and existing_bp and existing_assets and saw_latest_cursor:
                            break
                except Exception as e:
                    print(f"[RunManager] Notice: Could not retrieve previous turn artifacts: {e}")

            if not existing_code and not was_reset_baseline:
                try:
                    code_path = f"projects/{project_id}/ForgeUIPrototype.tsx"
                    file_bytes = supabase.storage.from_(settings.supabase_bucket).download(code_path)
                    if file_bytes:
                        existing_code = file_bytes.decode("utf-8", errors="replace")
                        print(f"[RunManager] Loaded existing code from storage fallback: {len(existing_code)} bytes")
                except Exception:
                    pass

            if was_reset_baseline:
                existing_last_stage = "none"
                existing_failed_node = None
            elif not existing_last_stage:
                # Backward-compatible stage inference for older projects persisted before cursor tracking
                if existing_files:
                    existing_last_stage = "verified"
                elif existing_bp and (existing_assets or (isinstance(existing_bp, dict) and existing_bp.get("logo_url"))):
                    existing_last_stage = "assets_ready"
                elif existing_bp:
                    existing_last_stage = "planned"
                else:
                    existing_last_stage = "none"

            run.last_completed_stage = existing_last_stage
            run.failed_node = existing_failed_node

            if existing_bp and not run.final_blueprint:
                run.final_blueprint = existing_bp
            if existing_files and not run.final_generated_files:
                run.final_generated_files = existing_files
            if existing_code and not run.final_react_code:
                run.final_react_code = existing_code
            if existing_deps and not run.final_generated_dependencies:
                run.final_generated_dependencies = existing_deps
            if existing_assets and not run.final_generated_assets:
                run.final_generated_assets = existing_assets

            # Regression-safe follow-up context:
            # - baseline_screenshot: last rendered screenshot of the current version (the critic's BEFORE image)
            # - version_history: recent versions so lost content can be restored from real code
            baseline_screenshot = None
            version_history: list[dict] = []
            if existing_files:
                try:
                    baseline_bytes = supabase.storage.from_(settings.supabase_bucket).download(
                        f"projects/{project_id}/screenshots/screenshot.png"
                    )
                    if baseline_bytes:
                        baseline_screenshot = {
                            "b64": base64.b64encode(baseline_bytes).decode("utf-8"),
                            "mime_type": "image/png",
                        }
                        print(f"[RunManager] Loaded baseline screenshot of current version ({len(baseline_bytes)} bytes)")
                except Exception as base_err:
                    print(f"[RunManager] Notice: No baseline screenshot available: {base_err}")
                try:
                    from services.version_history import load_version_history
                    version_history = load_version_history(supabase, project_id, keep_last=5)
                    if version_history:
                        print(f"[RunManager] Loaded {len(version_history)} recent version(s): {[v['version'] for v in version_history]}")
                except Exception as vh_err:
                    print(f"[RunManager] Notice: Could not load version history: {vh_err}")

            inputs = {
                "user_request": user_prompt,
                "project_id": project_id,
                "repair_attempts": 0,
                "syntax_attempts": 0,
                "visual_attempts": 0,
                "previous_critique": None,
                "static_audit": None,
                "render_error": None,
                "critique": None,
                "mode": mode,
                "attached_files": attached_files or [],
                "attached_images": attached_images,
                "blueprint": existing_bp,
                "react_code": existing_code,
                "generated_files": existing_files,
                "generated_dependencies": existing_deps or {},
                "generated_assets": existing_assets or [],
                "last_completed_stage": existing_last_stage,
                "failed_node": existing_failed_node,
                "preferred_theme": preferred_theme,
                "include_theme_toggle": include_theme_toggle,
                "baseline_screenshot": baseline_screenshot,
                "version_history": version_history,
                # Reset per-turn analysis fields so stale values from a previous turn never leak in
                "content_inventory": None,
                "restore_version": None,
                "restore_mode": None,
                "reference_visual_language": merged_url_visual_lang,
                "motion_ir": extracted_motion_ir,
                "url_reference_warnings": url_reference_warnings,
                "image_intent": "design_reference" if url_visual_languages else None,
            }
            context = ProjectContext(project_id=project_id)

            # 1. Persist user message to DB
            try:
                user_meta = {"attached_files": attached_files, "mode": mode, "thread_id": thread_id}
                if turn_id:
                    user_meta["turn_id"] = turn_id
                supabase.table("messages").insert({
                    "project_id": project_id,
                    "role": "user",
                    "content": raw_user_request,
                    "metadata": user_meta,
                }).execute()
            except Exception as e:
                print(f"[RunManager] Failed to persist user message: {e}")

            # 2. Fire non-blocking background auto-title task so pipeline starts with zero delay
            title_task = asyncio.create_task(
                self._auto_title_project(run, raw_user_request, user_prompt, attached_files)
            )

            # 3. Stream graph execution with auto-retry on transient connection drops
            is_interrupted, is_blocked, blocked_reason = await self._stream_graph_execution(
                run, inputs, config, context, completed_steps, turn_id
            )
            if is_interrupted:
                print(f"[RunManager] Pipeline paused for clarification for project {project_id}")
                return

            # Tier 4: Atomic Rollback Invariant
            # If this run was a follow-up revision (existing_files was present) and the generation still has fatal syntax OR runtime render errors
            # after all repair attempts, roll back to the previously working files so the user's working project is NEVER overwritten with broken code.
            if existing_files and run.final_generated_files:
                from services.ast_validator import validate_ts_syntax
                remaining_syntax_errors = validate_ts_syntax(run.final_generated_files)
                has_unresolved_failure = bool(remaining_syntax_errors or run.final_render_error)
                if has_unresolved_failure:
                    failure_reason = (
                        f"syntax errors in {list(remaining_syntax_errors.keys())}"
                        if remaining_syntax_errors
                        else f"runtime render error ({str(run.final_render_error)[:120]})"
                    )
                    print(f"[RunManager] Atomic rollback triggered: preserving working project files due to unresolved {failure_reason}")
                    run.final_generated_files = existing_files
                    if existing_code:
                        run.final_react_code = existing_code
                    if existing_deps:
                        run.final_generated_dependencies = existing_deps
                    if existing_bp:
                        run.final_blueprint = existing_bp
                    run.final_render_error = None
                    run.final_summary_msg = (
                        "The requested modification encountered a rendering error that could not be automatically resolved. "
                        "Your previous working application has been safely preserved."
                    )
                    self._broadcast(run, {
                        "event": "graph_update",
                        "data": json.dumps({
                            "node": "rollback",
                            "status": "completed",
                            "message": "Restored previous working version after unresolved render error.",
                            "generated_files": existing_files,
                            "react_code": existing_code,
                        }),
                    })

                    # Re-upload restored files to Supabase Storage so remote storage also stays clean
                    try:
                        if existing_code:
                            code_path = f"projects/{project_id}/ForgeUIPrototype.tsx"
                            supabase.storage.from_(settings.supabase_bucket).upload(
                                code_path, existing_code.encode("utf-8"),
                                {"content-type": "text/plain", "upsert": "true"},
                            )
                        for fpath, fcode in existing_files.items():
                            clean_fpath = fpath.lstrip("/")
                            file_cloud_path = f"projects/{project_id}/generated/{clean_fpath}"
                            supabase.storage.from_(settings.supabase_bucket).upload(
                                file_cloud_path, fcode.encode("utf-8"),
                                {"content-type": "text/plain", "upsert": "true"},
                            )
                    except Exception as rb_err:
                        print(f"[RunManager] Notice: Storage rollback re-upload failed: {rb_err}")

            # 4. Persist assistant response to DB
            try:
                assistant_content = (
                    blocked_reason
                    if is_blocked
                    else (run.final_summary_msg or "UI prototype generated successfully.")
                )
                asst_meta = {
                    "suggestions": run.final_suggestions,
                    "steps": [] if is_blocked else completed_steps,
                    "screenshot_url": run.final_screenshot_url,
                    "blueprint": run.final_blueprint,
                    "routes": run.final_routes or (run.final_blueprint.get("routes") if run.final_blueprint else []),
                    "react_code": run.final_react_code,
                    "generated_files": run.final_generated_files,
                    "generated_dependencies": run.final_generated_dependencies,
                    "generated_assets": run.final_generated_assets,
                    "usage_stats": run.final_usage_stats,
                    "last_completed_stage": run.last_completed_stage,
                    "failed_node": run.failed_node,
                    "status": "completed",
                    "thread_id": thread_id,
                }
                if turn_id:
                    asst_meta["turn_id"] = turn_id
                supabase.table("messages").insert({
                    "project_id": project_id,
                    "role": "assistant",
                    "content": assistant_content,
                    "metadata": asst_meta,
                }).execute()
            except Exception as e:
                print(f"[RunManager] Failed to persist assistant message: {e}")

            if not title_task.done():
                try:
                    await asyncio.wait_for(title_task, timeout=2.0)
                except Exception:
                    pass
            await self._sync_title_from_blueprint(run)
            await self._record_successful_build_if_applicable(run, is_blocked=is_blocked)

            run.status = "completed"
            run.completed_at = time.time()
            self._broadcast(run, {"event": "done", "data": json.dumps({"message": "Pipeline finished."})})
            print(f"[RunManager] Run completed successfully for project {project_id}")

        except asyncio.CancelledError:
            print(f"[RunManager] Pipeline cancelled/stopped by user for project {project_id}")
            run.status = "stopped"
            run.completed_at = time.time()
            stopped_failed_node = run.failed_node or run.active_node
            run.failed_node = stopped_failed_node
            self._broadcast(run, {
                "event": "stopped",
                "data": json.dumps({"message": "Generation stopped by user."}),
            })
            try:
                assistant_content = run.final_summary_msg or "Generation stopped by user."
                stopped_meta = {
                    "suggestions": run.final_suggestions,
                    "steps": completed_steps,
                    "screenshot_url": run.final_screenshot_url,
                    "blueprint": run.final_blueprint,
                    "routes": run.final_routes or (run.final_blueprint.get("routes") if run.final_blueprint else []),
                    "react_code": run.final_react_code,
                    "generated_files": run.final_generated_files,
                    "generated_dependencies": run.final_generated_dependencies,
                    "generated_assets": run.final_generated_assets,
                    "usage_stats": run.final_usage_stats,
                    "last_completed_stage": run.last_completed_stage,
                    "failed_node": stopped_failed_node,
                    "status": "stopped",
                    "thread_id": thread_id,
                }
                if turn_id:
                    stopped_meta["turn_id"] = turn_id
                supabase.table("messages").insert({
                    "project_id": project_id,
                    "role": "assistant",
                    "content": assistant_content,
                    "metadata": stopped_meta,
                }).execute()
            except Exception as db_err:
                print(f"[RunManager] Failed to record stopped message in DB: {db_err}")
            raise

        except Exception as e:
            import traceback
            traceback.print_exc()
            error_msg = str(e) or repr(e)
            is_rate_limit = any(
                term in error_msg.lower()
                for term in ["resource_exhausted", "429", "rate limit", "quota exceeded", "too many requests"]
            )
            is_overloaded = any(
                term in error_msg.lower()
                for term in ["503", "unavailable", "high demand", "overloaded"]
            )
            display_error = (
                "Gemini API rate limit reached. Please wait 30–60 seconds before retrying."
                if is_rate_limit
                else (
                    "The AI model is temporarily experiencing high demand (503). Please click Retry in a few seconds."
                    if is_overloaded
                    else error_msg
                )
            )
            print(f"[RunManager] Graph execution failed for project {project_id}: {error_msg} (is_rate_limit={is_rate_limit})")
            run.status = "error"
            run.error_msg = display_error
            run.completed_at = time.time()
            errored_failed_node = run.failed_node or run.active_node
            run.failed_node = errored_failed_node

            # If connection dropped or failed, reset graph pool so subsequent runs reconnect
            if any(term in error_msg.lower() for term in ["closed the connection", "requested address", "timeout", "broken pipe", "terminat"]):
                try:
                    from graph import reset_graph_pool
                    await reset_graph_pool()
                    print(f"[RunManager] Reset Postgres connection pool after connection error.")
                except Exception as r_err:
                    print(f"[RunManager] Failed to reset graph pool: {r_err}")

            # Record error in DB as an error turn (preserving completed blueprint/assets/files & cursor for clean resume)
            try:
                err_meta = {
                    "suggestions": [],
                    "steps": completed_steps,
                    "screenshot_url": run.final_screenshot_url,
                    "blueprint": run.final_blueprint,
                    "routes": run.final_routes or (run.final_blueprint.get("routes") if run.final_blueprint else []),
                    "react_code": run.final_react_code,
                    "generated_files": run.final_generated_files,
                    "generated_dependencies": run.final_generated_dependencies,
                    "generated_assets": run.final_generated_assets,
                    "usage_stats": run.final_usage_stats,
                    "last_completed_stage": run.last_completed_stage,
                    "failed_node": errored_failed_node,
                    "status": "rate_limited" if is_rate_limit else "error",
                    "error": display_error,
                    "is_rate_limit": is_rate_limit,
                    "thread_id": thread_id,
                }
                if turn_id:
                    err_meta["turn_id"] = turn_id
                supabase.table("messages").insert({
                    "project_id": project_id,
                    "role": "assistant",
                    "content": f"Rate limit reached: {display_error}" if is_rate_limit else f"Generation failed: {error_msg}",
                    "metadata": err_meta,
                }).execute()
            except Exception as db_err:
                print(f"[RunManager] Failed to record error message in DB: {db_err}")

            self._broadcast(run, {
                "event": "graph_update",
                "data": json.dumps({
                    "node": "error",
                    "status": "rate_limited" if is_rate_limit else "error",
                    "message": display_error,
                    "is_rate_limit": is_rate_limit,
                }),
            })
            self._broadcast(run, {"event": "error", "data": json.dumps({"message": display_error, "is_rate_limit": is_rate_limit})})
        finally:
            reset_model_tier(tier_token)
            _cleanup_project_output_dir(project_id)

    async def resume_run(
        self,
        project_id: str,
        action: str = "answer",
        answer: str = "",
        category: str = "",
        turn_id: str | None = None,
        payload: dict | None = None,
        model_tier: str | None = None,
        owner_user_id: str | None = None,
        is_unlimited: bool | None = None,
    ) -> ActiveRun:
        """
        Resumes an interrupted generation run with the user's clarification answer.
        """
        async with self._lock:
            run = self._runs.get(project_id)
            if not run:
                run = ActiveRun(
                    project_id=project_id,
                    user_request=answer,
                    model_tier="pro" if model_tier == "pro" else "free",
                    owner_user_id=owner_user_id,
                    is_unlimited=bool(is_unlimited),
                    status="working",
                )
                self._runs[project_id] = run
            else:
                if model_tier in ("free", "pro"):
                    run.model_tier = model_tier
                if owner_user_id:
                    run.owner_user_id = owner_user_id
                if is_unlimited is not None:
                    run.is_unlimited = is_unlimited

            run.status = "working"
            run.clarification = None

            # Retrieve thread_id from run or Supabase if needed
            thread_id = run.thread_id
            if not thread_id:
                try:
                    last_msg = (
                        supabase.table("messages")
                        .select("metadata")
                        .eq("project_id", project_id)
                        .order("created_at", desc=True)
                        .limit(1)
                        .execute()
                    )
                    if last_msg.data and last_msg.data[0].get("metadata", {}).get("thread_id"):
                        thread_id = last_msg.data[0]["metadata"]["thread_id"]
                except Exception as t_err:
                    print(f"[RunManager] Notice: Could not read thread_id from DB: {t_err}")

            if not thread_id:
                thread_id = f"thread-{project_id}"
            run.thread_id = thread_id

            # Persist user clarification response in DB
            user_content = answer if action != "skip" else "Proceed with build (use smart defaults)"
            try:
                user_meta = {
                    "type": "clarification_response",
                    "action": action,
                    "category": category,
                    "thread_id": thread_id,
                    "payload": payload or {},
                }
                if turn_id or run.turn_id:
                    user_meta["turn_id"] = turn_id or run.turn_id
                supabase.table("messages").insert({
                    "project_id": project_id,
                    "role": "user",
                    "content": user_content,
                    "metadata": user_meta,
                }).execute()
            except Exception as db_err:
                print(f"[RunManager] Failed to persist user clarification response: {db_err}")

            # Notify listeners of user response
            self._broadcast(run, {
                "event": "graph_update",
                "data": json.dumps({
                    "node": "user",
                    "status": "completed",
                    "message": user_content,
                })
            })
            self._broadcast(run, {
                "event": "graph_update",
                "data": json.dumps({
                    "node": "clarify",
                    "status": "working",
                    "message": "Evaluating requirements with your selection...",
                })
            })

            task = asyncio.create_task(
                self._resume_pipeline(run, action, answer, category, turn_id, payload or {})
            )

            def _handle_task_done(t: asyncio.Task):
                if not t.cancelled() and t.exception():
                    exc = t.exception()
                    print(f"[RunManager] Unhandled exception in resume task for project {project_id}: {exc}")
                    traceback.print_exception(type(exc), exc, exc.__traceback__)
                    run.status = "error"
                    run.error_msg = str(exc)
                    self._broadcast(run, {
                        "event": "graph_update",
                        "data": json.dumps({"node": "error", "status": "error", "message": f"Pipeline failed: {exc}"})
                    })
                    self._broadcast(run, {"event": "error", "data": json.dumps({"message": str(exc)})})

            task.add_done_callback(_handle_task_done)
            run.task = task
            return run

    async def _resume_pipeline(
        self,
        run: ActiveRun,
        action: str,
        answer: str,
        category: str,
        turn_id: str | None = None,
        payload: dict | None = None,
    ):
        project_id = run.project_id
        completed_steps: list[dict] = []
        tier_token = set_model_tier(run.model_tier)

        try:
            thread_id = run.thread_id or f"thread-{project_id}"
            config = {
                "configurable": {
                    "project_id": project_id,
                    "thread_id": thread_id,
                }
            }
            context = ProjectContext(project_id=project_id)
            resume_payload = {
                "action": action,
                "answer": answer,
                "category": category,
                "payload": payload or {},
            }
            inputs = Command(resume=resume_payload)

            is_interrupted, is_blocked, blocked_reason = await self._stream_graph_execution(
                run, inputs, config, context, completed_steps, turn_id
            )
            if is_interrupted:
                print(f"[RunManager] Resumed pipeline suspended for further clarification for project {project_id}")
                return

            # Persist assistant response to DB
            try:
                assistant_content = (
                    blocked_reason
                    if is_blocked
                    else (run.final_summary_msg or "UI prototype generated successfully.")
                )
                asst_meta = {
                    "suggestions": run.final_suggestions,
                    "steps": [] if is_blocked else completed_steps,
                    "screenshot_url": run.final_screenshot_url,
                    "blueprint": run.final_blueprint,
                    "routes": run.final_routes or (run.final_blueprint.get("routes") if run.final_blueprint else []),
                    "react_code": run.final_react_code,
                    "generated_files": run.final_generated_files,
                    "generated_dependencies": run.final_generated_dependencies,
                    "generated_assets": run.final_generated_assets,
                    "usage_stats": run.final_usage_stats,
                    "last_completed_stage": run.last_completed_stage,
                    "failed_node": run.failed_node,
                    "status": "completed",
                    "thread_id": thread_id,
                }
                if turn_id or run.turn_id:
                    asst_meta["turn_id"] = turn_id or run.turn_id
                supabase.table("messages").insert({
                    "project_id": project_id,
                    "role": "assistant",
                    "content": assistant_content,
                    "metadata": asst_meta,
                }).execute()
            except Exception as e:
                print(f"[RunManager] Failed to persist assistant message after resume: {e}")

            await self._sync_title_from_blueprint(run)
            await self._record_successful_build_if_applicable(run, is_blocked=False)

            run.status = "completed"
            run.completed_at = time.time()
            self._broadcast(run, {"event": "done", "data": json.dumps({"message": "Pipeline finished."})})
            print(f"[RunManager] Resumed run completed successfully for project {project_id}")

        except asyncio.CancelledError:
            print(f"[RunManager] Resumed pipeline stopped by user for project {project_id}")
            run.status = "stopped"
            run.completed_at = time.time()
            stopped_failed_node = run.failed_node or run.active_node
            run.failed_node = stopped_failed_node
            self._broadcast(run, {
                "event": "stopped",
                "data": json.dumps({"message": "Generation stopped by user."}),
            })
            try:
                stopped_meta = {
                    "suggestions": run.final_suggestions,
                    "steps": completed_steps,
                    "screenshot_url": run.final_screenshot_url,
                    "blueprint": run.final_blueprint,
                    "routes": run.final_routes or (run.final_blueprint.get("routes") if run.final_blueprint else []),
                    "react_code": run.final_react_code,
                    "generated_files": run.final_generated_files,
                    "generated_dependencies": run.final_generated_dependencies,
                    "generated_assets": run.final_generated_assets,
                    "usage_stats": run.final_usage_stats,
                    "last_completed_stage": run.last_completed_stage,
                    "failed_node": stopped_failed_node,
                    "status": "stopped",
                    "thread_id": thread_id,
                }
                if turn_id or run.turn_id:
                    stopped_meta["turn_id"] = turn_id or run.turn_id
                supabase.table("messages").insert({
                    "project_id": project_id,
                    "role": "assistant",
                    "content": run.final_summary_msg or "Generation stopped by user.",
                    "metadata": stopped_meta,
                }).execute()
            except Exception as db_err:
                print(f"[RunManager] Failed to record resumed stopped message to DB: {db_err}")
            raise

        except Exception as e:
            traceback.print_exc()
            error_msg = str(e) or repr(e)
            run.status = "error"
            run.error_msg = error_msg
            run.completed_at = time.time()
            errored_failed_node = run.failed_node or run.active_node
            run.failed_node = errored_failed_node
            self._broadcast(run, {
                "event": "graph_update",
                "data": json.dumps({"node": "error", "status": "error", "message": error_msg})
            })
            self._broadcast(run, {"event": "error", "data": json.dumps({"message": error_msg})})
            try:
                supabase.table("messages").insert({
                    "project_id": project_id,
                    "role": "assistant",
                    "content": f"Generation failed: {error_msg}",
                    "metadata": {
                        "steps": completed_steps,
                        "screenshot_url": run.final_screenshot_url,
                        "blueprint": run.final_blueprint,
                        "routes": run.final_routes or (run.final_blueprint.get("routes") if run.final_blueprint else []),
                        "react_code": run.final_react_code,
                        "generated_files": run.final_generated_files,
                        "generated_dependencies": run.final_generated_dependencies,
                        "generated_assets": run.final_generated_assets,
                        "usage_stats": run.final_usage_stats,
                        "last_completed_stage": run.last_completed_stage,
                        "failed_node": errored_failed_node,
                        "status": "error",
                        "error": error_msg,
                        "thread_id": thread_id,
                        "turn_id": turn_id or run.turn_id,
                    }
                }).execute()
            except Exception as db_err:
                print(f"[RunManager] Failed to record resume error to DB: {db_err}")
        finally:
            reset_model_tier(tier_token)
            _cleanup_project_output_dir(project_id)

    async def subscribe(self, project_id: str) -> AsyncGenerator[dict, None]:
        """
        Subscribes an SSE client to the run for a project.
        Replays past buffered events first, then streams live events.
        """
        run = self._runs.get(project_id)
        if not run:
            # No active run found, send immediate done
            yield {"event": "done", "data": json.dumps({"message": "No active run."})}
            return

        # 1. Replay buffered events
        for event in list(run.events):
            yield event

        # If already completed, errored, or stopped, yield terminal event and stop here
        if run.status in ("completed", "error", "stopped"):
            if run.status == "error":
                yield {"event": "error", "data": json.dumps({"message": run.error_msg or "Generation failed."})}
            elif run.status == "stopped":
                yield {"event": "stopped", "data": json.dumps({"message": "Run stopped by user."})}
            elif run.status == "completed":
                yield {"event": "done", "data": json.dumps({"message": "Completed."})}
            return

        # 2. Subscribe to live events
        queue: asyncio.Queue = asyncio.Queue()
        run.listeners.add(queue)

        try:
            while True:
                try:
                    sse_event = await asyncio.wait_for(queue.get(), timeout=2.0)
                    yield sse_event
                    if sse_event.get("event") in ("done", "error", "stopped"):
                        break
                except asyncio.TimeoutError:
                    if run.status in ("completed", "error", "stopped"):
                        if run.status == "error":
                            yield {"event": "error", "data": json.dumps({"message": run.error_msg or "Generation failed."})}
                        elif run.status == "stopped":
                            yield {"event": "stopped", "data": json.dumps({"message": "Run stopped by user."})}
                        elif run.status == "completed":
                            yield {"event": "done", "data": json.dumps({"message": "Completed."})}
                        break
                    elif run.status == "awaiting_input":
                        continue
                    elif run.task and run.task.done():
                        if run.task.exception():
                            err = str(run.task.exception())
                            yield {"event": "error", "data": json.dumps({"message": err})}
                        else:
                            yield {"event": "done", "data": json.dumps({"message": "Completed."})}
                        break
                    else:
                        # Periodic keepalive ping prevents browser/proxy from timing out during long QA / critic passes
                        yield {"event": "ping", "data": ""}
        except asyncio.CancelledError:
            # Client disconnected/reloaded; keep background task running!
            pass
        finally:
            run.listeners.discard(queue)


# Singleton instance exported across the backend application
run_manager = RunManager()
