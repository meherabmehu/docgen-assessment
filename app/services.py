"""Builds the template context and renders the Word document."""

import os
import shutil
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from docxtpl import DocxTemplate

from app.summary import build_summary
from app.utils import calculate_total, format_amount, format_date, safe_filename

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = BASE_DIR / "templates" / "application_template.docx"
OUTPUT_DIR = BASE_DIR / "output"


def build_context(data, context=None):
    context = {} if context is None else dict(context)
    context["applicant_name"] = data["applicant_name"].strip()
    context["address"] = (data.get("address") or "").strip()
    context["application_date"] = format_date(data["application_date"])
    if data["is_priority"] == True:
        context["is_priority"] = True
    else:
        context["is_priority"] = False
    context["remarks"] = data.get("remarks")
    context["reference_number"] = data.get("reference_number")
    context["currency"] = data.get("currency", "BDT")
    items = []
    for item in data["items"]:
        new_item = {}
        new_item["description"] = item["description"]
        new_item["amount"] = item["amount"]
        new_item["amount_display"] = format_amount(item["amount"])
        items.append(new_item)
    context["items"] = items
    total = calculate_total(data["items"])
    context["total"] = total
    context["total_display"] = format_amount(total)
    context["item_count"] = len(data["items"])
    context["summary"] = build_summary(context) if data.get("include_summary") else None
    return context


def render_document(context):
    """Fill the Word template and save it in the output folder. Returns the path."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = DocxTemplate(str(TEMPLATE_PATH))
    doc.render(context, autoescape=True)
    out_path = OUTPUT_DIR / safe_filename(context["applicant_name"])
    temporary = NamedTemporaryFile(dir=OUTPUT_DIR, suffix=".tmp", delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            doc.save(temporary)
        temporary_path.replace(out_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return out_path


def convert_to_pdf(docx_path):
    """Publish a complete PDF when a local converter succeeds."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    word = None
    if not soffice and os.name == "nt" and os.getenv("DOCGEN_WORD_PDF") == "1":
        word = shutil.which("powershell.exe")
    if not soffice and not word:
        return None

    source = Path(docx_path).absolute()
    destination = source.with_suffix(".pdf")
    try:
        with TemporaryDirectory(prefix=".pdf-", dir=source.parent) as scratch:
            scratch_path = Path(scratch)
            converted = scratch_path / destination.name
            environment = None
            if soffice:
                profile = (scratch_path / "profile").as_uri()
                command = [
                    soffice, f"-env:UserInstallation={profile}", "--headless", "--convert-to",
                    "pdf", "--outdir", scratch, str(source),
                ]
            else:
                script = Path(__file__).with_name("export_word_pdf.ps1").read_text(encoding="utf-8")
                command = [word, "-NoProfile", "-NonInteractive", "-Command", script]
                environment = os.environ | {
                    "DOCGEN_WORD_INPUT": str(source), "DOCGEN_WORD_OUTPUT": str(converted),
                }
            subprocess.run(
                command, check=True, capture_output=True, timeout=30, env=environment,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            with converted.open("rb") as file:
                header = file.read(5)
                size = file.seek(0, os.SEEK_END)
                file.seek(max(size - 1024, 0))
                if header != b"%PDF-" or not file.read().rstrip().endswith(b"%%EOF"):
                    return None
            return converted.replace(destination)
    except (OSError, subprocess.SubprocessError):
        return None
