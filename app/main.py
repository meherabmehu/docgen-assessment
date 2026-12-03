from typing import Optional

from fastapi import FastAPI

from app import db
from app.models import ApplicationRequest
from app.services import build_context, render_document

app = FastAPI(title="Application Document Generator")

db.init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/generate")
def generate(request: ApplicationRequest):
    data = request.model_dump()
    context = build_context(data)
    file_path = render_document(context)
    try:
        doc_id = db.save_document(context["applicant_name"], str(file_path), context["total"])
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
