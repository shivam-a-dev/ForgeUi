# api/routes.py
from pydantic import BaseModel
from langgraph.types import Command
from supabase import create_client
from config import get_settings
from models import fast_model, transcribe_audio_whisper
import uuid
import json
from fastapi import APIRouter, Request, UploadFile, File, HTTPException
from sse_starlette.sse import EventSourceResponse
from api.schemas import GenerateRequest
from schemas import ProjectContext
from graph import get_graph
from slowapi import Limiter
from slowapi.util import get_remote_address

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)

from services.run_manager import run_manager

settings = get_settings()
supabase = create_client(settings.supabase_url, settings.supabase_secret_key.get_secret_value())


@router.post("/generate")
@limiter.limit("10/minute")
async def generate_ui(request: Request, payload: GenerateRequest):
    """
    Initiates or attaches to a background generation run.
    Execution continues in the background independently of the HTTP connection.
    """
    print(f"[generate_ui] project={payload.project_id} mode={payload.mode} request={payload.user_request[:60]}")
    user_prompt = payload.user_request
    image_extensions = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp')
    doc_files = [f for f in (payload.attached_files or []) if not f.lower().endswith(image_extensions)]
    if doc_files:
        user_prompt = f"{user_prompt} (Refer to attached project documents: {', '.join(doc_files)})"

    await run_manager.start_run(
        project_id=payload.project_id,
        user_request=payload.user_request,
        user_prompt=user_prompt,
        attached_files=payload.attached_files or [],
        mode=payload.mode,
        turn_id=payload.turn_id,
        preferred_theme=payload.preferred_theme,
        include_theme_toggle=payload.include_theme_toggle,
    )

    return EventSourceResponse(run_manager.subscribe(payload.project_id))


@router.get("/projects/{project_id}/stream")
async def stream_project_generation(request: Request, project_id: str):
    """
    Reconnects to an active or recently completed generation stream.
    Replays all buffered events so reloaded or returning clients catch up immediately.
    """
    return EventSourceResponse(run_manager.subscribe(project_id))


@router.get("/projects/{project_id}/status")
async def get_project_generation_status(project_id: str):
    """
    Checks if a project has an active generation running in the background.
    """
    state = run_manager.get_run_state(project_id)
    if state:
        return state
    return {
        "project_id": project_id,
        "is_running": False,
        "status": "idle",
        "events_count": 0,
    }


class StopRequest(BaseModel):
    project_id: str


@router.post("/projects/{project_id}/stop")
async def stop_project_generation(project_id: str):
    """
    Stops an ongoing background generation for the specified project.
    """
    stopped = await run_manager.stop_run(project_id)
    return {"project_id": project_id, "stopped": stopped}


@router.post("/stop")
async def stop_generation(payload: StopRequest):
    """
    Alternative endpoint to stop an ongoing generation using a JSON body.
    """
    stopped = await run_manager.stop_run(payload.project_id)
    return {"project_id": payload.project_id, "stopped": stopped}


@router.post("/transcribe")
@limiter.limit("30/minute")
async def transcribe_audio(request: Request, file: UploadFile = File(...)):
    """
    Transcribes uploaded audio speech to text using OpenAI Whisper.
    Automatically falls back to Groq Whisper if OpenAI is unavailable.
    """
    try:
        audio_bytes = await file.read()
        if not audio_bytes:
            raise HTTPException(status_code=400, detail="Empty audio file received.")

        filename = file.filename or "recording.webm"
        content_type = file.content_type or "audio/webm"

        text = await transcribe_audio_whisper(filename, audio_bytes, content_type)
        return {"text": text}

    except HTTPException:
        raise
    except Exception as e:
        print(f"[Whisper] Transcription failed: {e}")
        raise HTTPException(status_code=500, detail=f"Audio transcription failed: {str(e)}")



class ResumeRequest(BaseModel):
    project_id: str
    action: str = "answer"  # "answer" | "skip" | "modify"
    answer: str | None = None
    prompt: str | None = None
    category: str | None = None
    turn_id: str | None = None
    payload: dict | None = None


@router.post("/resume")
@router.post("/api/v1/resume")
@router.post("/projects/{project_id}/resume")
@limiter.limit("20/minute")
async def resume_generation(request: Request, body: ResumeRequest, project_id: str | None = None):
    target_project_id = project_id or body.project_id
    answer_text = body.answer or body.prompt or ""
    print(f"[resume_generation] Resuming project={target_project_id} action={body.action} answer={answer_text[:60]}")

    await run_manager.resume_run(
        project_id=target_project_id,
        action=body.action,
        answer=answer_text,
        category=body.category or "",
        turn_id=body.turn_id,
        payload=body.payload or {},
    )

    return EventSourceResponse(run_manager.subscribe(target_project_id))