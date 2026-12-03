from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from app import db, services
from app.models import ApplicationRequest
from app.services import build_context, render_document

@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Application Document Generator", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(_request, exc: RequestValidationError):
    # Keep raw applicant data and values such as NaN out of the JSON error body.
    errors = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/generate")
def generate(request: ApplicationRequest):
    data = request.model_dump()
    context = build_context(data)
    file_path = render_document(context)
    try:
        doc_id = db.save_document(
            context["applicant_name"], str(file_path), context["total"],
            application_date=request.application_date,
        )
    except Exception:
        file_path.unlink(missing_ok=True)
        raise
    return {
        "id": doc_id,
        "file_path": str(file_path),
        "total": context["total_display"],
    }


@app.get("/documents")
def documents(name: Optional[str] = None):
    if name:
        return db.search_documents(name)
    return db.list_documents()


def _download_path(file_path: str) -> Path:
    root = services.OUTPUT_DIR.absolute()
    candidate = Path(file_path)
    if not candidate.is_absolute():
        if candidate.anchor:
            raise ValueError("expected an absolute or output-relative document path")
        if candidate.parts and candidate.parts[0].casefold() in {"output", root.name.casefold()}:
            candidate = Path(*candidate.parts[1:])
        candidate = root / candidate

    relative = candidate.relative_to(root)
    if ".." in relative.parts or candidate.suffix.lower() != ".docx":
        raise ValueError("expected a DOCX in the output directory")
    resolved = candidate.resolve(strict=True)
    resolved.relative_to(root.resolve())
    if not resolved.is_file() or resolved.suffix.lower() != ".docx":
        raise ValueError("expected a DOCX file")
    return resolved


@app.get("/documents/{doc_id}/download", response_class=FileResponse)
def download_document(doc_id: int):
    record = db.get_document(doc_id) if 0 < doc_id < 2**63 else None
    if record is None:
        raise HTTPException(status_code=404, detail="Document not found")
    try:
        path = _download_path(record["file_path"])
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Document file not found") from exc
    return FileResponse(
        path, filename=path.name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@app.get("/reports/monthly")
def monthly_report(year: int = Query(ge=1, le=9999)):
    """Return nominal totals grouped by application month, with no currency conversion."""
    return db.monthly_report(year)
