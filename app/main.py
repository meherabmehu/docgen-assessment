from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import db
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


@app.get("/reports/monthly")
def monthly_report(year: int = Query(ge=1, le=9999)):
    """Return nominal totals grouped by application month, with no currency conversion."""
    return db.monthly_report(year)
