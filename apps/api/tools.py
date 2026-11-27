
from models import embedding_model
from pathlib import Path
from langchain.tools import ToolRuntime, tool
from supabase import Client, create_client
from pypdf import PdfReader
from config import get_settings
import io

from schemas import ProjectContext

settings = get_settings()

SUPABASE_SECRET_KEY = settings.supabase_secret_key.get_secret_value()
SUPABASE_BUCKET = settings.supabase_bucket


supabase: Client = create_client(
    supabase_url=settings.supabase_url,
    supabase_key=SUPABASE_SECRET_KEY
)

def project_folder(project_id: str) -> str:
    if not project_id:
        raise ValueError("project_id is required")

    return f"projects/{project_id}"


def get_project_folder(
    runtime: ToolRuntime[ProjectContext]
) -> str:
    ctx = getattr(runtime, "context", None)
    project_id = getattr(ctx, "project_id", None) if ctx else None

    if not project_id:
        raise ValueError("Missing project context.")
    return project_folder(project_id)

def validate_filename(filename: str) -> str:
    if not filename:
        raise ValueError("Filename is required.")

    if "/" in filename or "\\" in filename:
        raise ValueError("Nested paths are not allowed.")

    if ".." in filename:
        raise ValueError("Invalid filename.")

    if Path(filename).name != filename:
        raise ValueError("Invalid filename.")

    return filename


@tool
def list_project_files(
    runtime: ToolRuntime[ProjectContext],
) -> list[str]:
    """
    List files available for the current ForgeUI project.
    """
    try:
        folder = get_project_folder(runtime)

        files = (
            supabase.storage
            .from_(SUPABASE_BUCKET)
            .list(
                folder,
                {
                    "limit": 100,
                    "offset": 0,
                    "sortBy": {"column": "name", "order": "asc"},
                },
            )
        )

        # If the folder is empty or doesn't exist yet, return an empty list
        if not files:
            return []
            
        return [item["name"] for item in files if item.get("name")]
    except Exception as e:
        # If Supabase throws a 404 because the folder doesn't exist yet, return empty
        # Log the error in production, but return [] to the agent so it knows there are no docs
        print(f"Supabase list error (safe to ignore if new project): {e}")
        return []

@tool
def read_project_pdf(
    filename: str,
    runtime: ToolRuntime[ProjectContext],
    max_pages: int = 10,
) -> dict:
    """
    Read text from a PDF in the current project.

    Use this when a PRD, requirements document, brand guide,
    specification, or other uploaded PDF contains information
    needed for your assigned task.

    Args:
        filename: Name of the PDF returned by list_project_files.
        max_pages: Maximum number of pages to inspect.
    """
    try:
        filename = validate_filename(filename)
        folder = get_project_folder(runtime)
        object_path = f"{folder}/{filename}"

        file_bytes = (
            supabase.storage
            .from_(SUPABASE_BUCKET)
            .download(object_path)
        )

        if not filename.lower().endswith(".pdf"):
            text = file_bytes.decode("utf-8", errors="replace")[:30_000]
            return {
                "filename": filename,
                "total_pages": 1,
                "pages_returned": 1,
                "pages": [{"page": 1, "text": text}],
            }

        max_pages = max(1, min(max_pages, 15))
        reader = PdfReader(io.BytesIO(file_bytes))
        pages = []

        for index, page in enumerate(reader.pages[:max_pages]):
            text = page.extract_text() or ""
            pages.append(
                {
                    "page": index + 1,
                    "text": text[:6000],
                }
            )

        return {
            "filename": filename,
            "total_pages": len(reader.pages),
            "pages_returned": len(pages),
            "pages": pages,
        }
    except Exception as e:
        return {
            "filename": filename,
            "error": f"Failed to read PDF '{filename}': {e}",
            "pages": [],
        }


@tool
def read_project_text_file(
    filename: str,
    runtime: ToolRuntime[ProjectContext],
) -> str:
    """
    Read a text-based document from the current project.

    Supports Markdown, text, and JSON files. If a PDF file is requested,
    its extracted text will be returned automatically.

    Args:
        filename: Name of the file returned by list_project_files.
    """
    try:
        filename = validate_filename(filename)
        folder = get_project_folder(runtime)
        object_path = f"{folder}/{filename}"

        file_bytes = (
            supabase.storage
            .from_(SUPABASE_BUCKET)
            .download(object_path)
        )

        suffix = Path(filename).suffix.lower()

        # If agent called read_project_text_file on a PDF, automatically extract and return its text
        if suffix == ".pdf":
            reader = PdfReader(io.BytesIO(file_bytes))
            pages_text = []
            for i, page in enumerate(reader.pages[:10]):
                txt = page.extract_text() or ""
                if txt.strip():
                    pages_text.append(f"--- Page {i + 1} ---\n{txt.strip()}")
            return "\n\n".join(pages_text) if pages_text else "Empty PDF or unextractable text."

        allowed_extensions = {
            ".txt",
            ".md",
            ".json",
        }

        if suffix not in allowed_extensions:
            return f"Error: Unsupported text file type '{suffix}' for {filename}."

        return file_bytes.decode(
            "utf-8", errors="replace"
        )[:30_000]
    except Exception as e:
        return f"Error reading file '{filename}': {e}"


@tool
def search_project_documents(
    query: str,
    runtime: ToolRuntime[ProjectContext],
) -> list[dict]:
    """
    Searches all uploaded project documents (PRDs, brand guides, notes) 
    for information related to your query.
    Use this to find specific facts, colors, or requirements.
    """
    try:
        ctx = getattr(runtime, "context", None)
        project_id = getattr(ctx, "project_id", None) if ctx else None
        if not project_id:
            return []

        # Fast check: If storage folder has no files, return empty without calling embedding model
        try:
            folder = project_folder(project_id)
            files = supabase.storage.from_(SUPABASE_BUCKET).list(folder, {"limit": 1})
            if not files:
                return []
        except Exception:
            return []

        # 1. Embed the agent's query
        query_vector = embedding_model.embed_query(query)

        # 2. Call the Supabase RPC function
        response = supabase.rpc(
            "match_documents",
            {
                "query_embedding": query_vector,
                "project_id_filter": project_id,
                "match_count": 4
            }
        ).execute()

        if not response.data:
            return []

        # 3. Return the matched chunks to the LLM
        return [
            {"content": item["content"], "source": item["metadata"].get("source", "unknown"), "similarity": item["similarity"]}
            for item in response.data
        ]
    except Exception as e:
        print(f"[Tools] search_project_documents safe fallback: {e}")
        return []

DOCUMENT_TOOLS = [
    list_project_files,
    search_project_documents
]