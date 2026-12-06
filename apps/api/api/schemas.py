# api/schemas.py
from typing import Literal
from pydantic import BaseModel, Field
from datetime import datetime

class GenerateRequest(BaseModel):
    project_id: str = Field(..., description="Must be created via POST /projects first.")
    user_request: str = Field(..., description="The user's product idea or prompt")
    attached_files: list[str] = Field(default_factory=list, description="Optional list of attached filenames")
    mode: str = "plan"
    model_tier: Literal["free", "pro"] = Field(
        default="free",
        description="Requested LLM tier ('free' = Standard free models, 'pro' = Gated frontier models).",
    )
    turn_id: str | None = Field(default=None, description="Client turn ID for idempotency and history reconciliation")
    preferred_theme: str | None = Field(default=None, description="Preferred theme mode: 'light', 'dark', or 'auto'")
    include_theme_toggle: bool | None = Field(default=None, description="Whether to explicitly generate an interactive in-app theme toggle button")

class GraphEvent(BaseModel):
    node: str
    status: str | None = None
    message: str

class ProjectCreateResponse(BaseModel):
    project_id: str
    title: str
    message: str

class ProjectUpdateRequest(BaseModel):
    title: str = Field(..., description="The new title for the project")

class ProjectMetadata(BaseModel):
    id: str
    title: str
    created_at: datetime

class ProjectResponse(BaseModel):
    project_id: str
    message: str

class FileUploadResponse(BaseModel):
    path: str
    message: str

class CollectionCreateRequest(BaseModel):
    name: str

class CollectionFileAddRequest(BaseModel):
    filenames: list[str]

class RestoreVersionRequest(BaseModel):
    turn_id: str | None = Field(
        default=None,
        description="Target turn_id to restore. If omitted, restores the immediately preceding version (Undo latest edit).",
    )

class PrepareEditRequest(BaseModel):
    turn_id: str = Field(
        ...,
        description="Turn ID of the user message being edited; reverts active project state to right before this turn.",
    )