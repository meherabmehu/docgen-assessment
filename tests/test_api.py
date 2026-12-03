import json
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import db, services
from app.main import app


SAMPLES = Path(__file__).resolve().parents[1] / "sample_data"
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "documents.db")
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path / "output")
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def valid_request(**fields):
    return {
        "applicant_name": "Test Applicant",
        "application_date": date.today().isoformat(),
        "items": [{"description": "Fee", "amount": 1}],
        **fields,
    }


def assert_no_documents():
    assert db.list_documents() == []
    assert not services.OUTPUT_DIR.exists() or list(services.OUTPUT_DIR.iterdir()) == []


def test_health_and_startup(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert db.DB_PATH.is_file()


@pytest.mark.parametrize("sample_path", sorted(SAMPLES.glob("request_*.json")), ids=lambda path: path.stem)
def test_all_sample_requests(client, sample_path):
    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    response = client.post("/generate", json=sample)
    if sample_path.name == "request_invalid.json":
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert {tuple(error["loc"]) for error in errors} == {
            ("body", "application_date"), ("body", "items", 0, "amount"),
        }
        assert_no_documents()
        return

    assert response.status_code == 200, response.text
    result = response.json()
    record = db.get_document(result["id"])
    name = sample["applicant_name"].strip()
    assert record["applicant_name"] == name
    assert record["file_path"] == result["file_path"]
    assert record["application_date"] == sample["application_date"]
    assert client.get("/documents", params={"name": name}).json()[0]["id"] == result["id"]

    download = client.get(f"/documents/{result['id']}/download")
    assert download.status_code == 200
    document = Document(BytesIO(download.content))
    paragraphs = [paragraph.text for paragraph in document.paragraphs]
    name_index = paragraphs.index(f"Applicant Name: {name}")
    address = (sample.get("address") or "").strip()
    reference = sample.get("reference_number")
    if reference:
        assert paragraphs[name_index + 1] == f"Reference No: {reference}"
        assert paragraphs[name_index + 2] == f"Address: {address}"
    else:
        assert paragraphs[name_index + 1] == f"Address: {address}"
        assert all("Reference No:" not in paragraph for paragraph in paragraphs)
    application_date = date.fromisoformat(sample["application_date"])
    assert f"Application Date: {application_date:%d/%m/%Y}" in paragraphs
    assert any(text.startswith("PRIORITY APPLICATION:") for text in paragraphs) == bool(sample.get("is_priority"))
    remarks = sample.get("remarks")
    assert [text for text in paragraphs if text.startswith("Remarks:")] == ([f"Remarks: {remarks}"] if remarks else [])

    currency = sample.get("currency", "BDT")
    items = sample["items"]
    total = sum(Decimal(str(item["amount"])) for item in items)
    assert result["total"] == f"{total:,.2f}"
    assert record["total_amount"] == float(total)
    expected_rows = [("Description", "Amount")]
    expected_rows.extend(
        (item["description"], f"{currency} {Decimal(str(item['amount'])):,.2f}") for item in items
    )
    expected_rows.append(("Total", f"{currency} {total:,.2f}"))
    assert [tuple(cell.text for cell in row.cells) for row in document.tables[0].rows] == expected_rows


@pytest.mark.parametrize(
    ("fields", "error_location"),
    [
        pytest.param({"items": []}, ("items",), id="empty-items"),
        pytest.param({"items": [{"description": "Fee", "amount": 0}]}, ("items", 0, "amount"), id="zero-fee"),
        pytest.param({"items": [{"description": "Fee", "amount": -1}]}, ("items", 0, "amount"), id="negative-fee"),
        pytest.param({"items": [{"description": "Fee", "amount": float("nan")}]}, ("items", 0, "amount"), id="raw-nan"),
        pytest.param({"items": [{"description": "Fee", "amount": float("inf")}]}, ("items", 0, "amount"), id="raw-infinity"),
        pytest.param({"items": [{"description": "Fee", "amount": "Infinity"}]}, ("items", 0, "amount"), id="quoted-infinity"),
        pytest.param({"items": [{"description": "Fee", "amount": "0.001"}]}, ("items", 0, "amount"), id="fraction-of-a-cent"),
        pytest.param({"items": [{"description": "Fee", "amount": "1e30"}]}, ("items", 0, "amount"), id="amount-out-of-range"),
        pytest.param({"items": [{"description": "  ", "amount": 1}]}, ("items", 0, "description"), id="blank-description"),
        pytest.param({"application_date": "2026-02-30"}, ("application_date",), id="impossible-date"),
        pytest.param({"application_date": "2026-1-1"}, ("application_date",), id="noncanonical-date"),
        pytest.param({"application_date": "20260101"}, ("application_date",), id="compact-date"),
        pytest.param({"application_date": (date.today() + timedelta(days=1)).isoformat()}, ("application_date",), id="future-date"),
        pytest.param({"applicant_name": " \t"}, ("applicant_name",), id="blank-name"),
        pytest.param({"applicant_name": None}, ("applicant_name",), id="null-name"),
        pytest.param({"applicant_name": "Applicant\u0001Name"}, ("applicant_name",), id="invalid-word-character"),
        pytest.param({"currency": "US$"}, ("currency",), id="invalid-currency-code"),
        pytest.param({"currency": "ZZZ"}, ("currency",), id="unknown-currency-code"),
    ],
)
def test_invalid_requests_return_422_without_creating_files_or_records(client, fields, error_location):
    response = client.post(
        "/generate", content=json.dumps(valid_request(**fields)),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422, response.text
    errors = response.json()["detail"]
    assert tuple(errors[0]["loc"]) == ("body", *error_location)
    assert errors[0]["msg"]
    assert all("input" not in error for error in errors)
    assert_no_documents()


@pytest.mark.parametrize("application_date", [date.today().isoformat(), "2024-02-29"])
def test_valid_date_boundaries_and_explicit_optional_nulls(client, application_date):
    response = client.post("/generate", json=valid_request(
        application_date=application_date, address=None, reference_number=None, remarks=None,
    ))
    assert response.status_code == 200
    assert db.get_document(response.json()["id"])["application_date"] == application_date


def test_concurrent_requests_with_the_same_name_keep_their_own_files_and_remarks(client):
    def generate(index):
        remarks = f"Applicant remark {index}" if index % 2 else None
        response = client.post("/generate", json=valid_request(
            applicant_name="কাল্পনিক আবেদনকারী অরুণ",
            remarks=remarks,
            items=[{"description": f"Fee for request {index}", "amount": index + 1}],
        ))
        assert response.status_code == 200, response.text
        return index, remarks, response.json()

    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(generate, range(8)))

    assert len({result["id"] for _, _, result in results}) == 8
    assert len({result["file_path"] for _, _, result in results}) == 8
    assert len(client.get("/documents").json()) == 8
    for index, remarks, result in results:
        document = Document(result["file_path"])
        rendered_remarks = [p.text for p in document.paragraphs if p.text.startswith("Remarks:")]
        assert rendered_remarks == ([f"Remarks: {remarks}"] if remarks else [])
        assert document.tables[0].cell(1, 0).text == f"Fee for request {index}"
        assert db.get_document(result["id"])["total_amount"] == index + 1


def test_db_insert_error_removes_generated_document(client, monkeypatch):
    def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("simulated insert failure")

    monkeypatch.setattr(db, "save_document", unavailable)
    assert client.post("/generate", json=valid_request()).status_code == 500
    assert_no_documents()


def test_download_returns_word_with_content_disposition_and_accepts_legacy_relative_path(client):
    saved = client.post("/generate", json=valid_request()).json()
    expected = Path(saved["file_path"])
    legacy_id = db.save_document("Example", f"output/{expected.name}", 1)

    for doc_id in (saved["id"], legacy_id):
        response = client.get(f"/documents/{doc_id}/download")
        assert response.status_code == 200
        assert response.headers["content-type"] == DOCX_MEDIA_TYPE
        assert "attachment;" in response.headers["content-disposition"]
        assert expected.name in response.headers["content-disposition"]
        assert response.content == expected.read_bytes()


def test_download_returns_404_for_unknown_missing_or_outside_files(client, tmp_path):
    outside = tmp_path / "outside.docx"
    outside.write_bytes(b"local file outside output")
    services.OUTPUT_DIR.mkdir()
    for file_path in ("output/missing.docx", str(outside), "../outside.docx", "output/../outside.docx"):
        doc_id = db.save_document("Example", file_path, 1)
        assert client.get(f"/documents/{doc_id}/download").status_code == 404

    for unknown_id in (0, 999, 2**63):
        assert client.get(f"/documents/{unknown_id}/download").status_code == 404


def test_report_endpoint_returns_twelve_months_and_validates_year(client):
    db.save_document("Example", "example.docx", 15.75, application_date="2026-11-01")
    response = client.get("/reports/monthly?year=2026")
    assert response.status_code == 200
    months = response.json()
    assert len(months) == 12
    assert months[10] == {"month": "2026-11", "document_count": 1, "total_amount": 15.75}
    assert sum(month["document_count"] for month in months) == 1
    assert client.get("/reports/monthly?year=0").status_code == 422


def test_pdf_request_keeps_the_docx_when_no_converter_is_available(client, monkeypatch):
    monkeypatch.setattr(services.shutil, "which", lambda _name: None)
    response = client.post("/generate", json=valid_request(include_pdf=True))

    assert response.status_code == 200
    document = response.json()
    assert document["pdf_path"] is None
    assert client.get(f"/documents/{document['id']}/download").status_code == 200
    assert client.get(f"/documents/{document['id']}/download?format=pdf").status_code == 404


def test_pdf_request_and_download_preserve_converter_bytes(client, monkeypatch):
    pdf = b"%PDF-1.7\nconverter test bytes\n%%EOF\n"

    def run_converter(command, **options):
        output = Path(command[command.index("--outdir") + 1])
        (output / Path(command[-1]).with_suffix(".pdf").name).write_bytes(pdf)

    monkeypatch.setattr(services.shutil, "which", lambda name: name)
    monkeypatch.setattr(services.subprocess, "run", run_converter)
    response = client.post("/generate", json=valid_request(include_pdf=True))

    assert response.status_code == 200
    document = response.json()
    assert Path(document["pdf_path"]).read_bytes() == pdf
    download = client.get(f"/documents/{document['id']}/download?format=pdf")
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert download.content == pdf


def test_pdf_conversion_timeout_cleans_partial_output(client, monkeypatch):
    def fail_converter(command, **options):
        output = Path(command[command.index("--outdir") + 1])
        (output / Path(command[-1]).with_suffix(".pdf").name).write_bytes(b"incomplete")
        raise subprocess.TimeoutExpired(command, options["timeout"])

    monkeypatch.setattr(services.shutil, "which", lambda name: name)
    monkeypatch.setattr(services.subprocess, "run", fail_converter)
    response = client.post("/generate", json=valid_request(include_pdf=True))

    assert response.status_code == 200
    assert response.json()["pdf_path"] is None
    assert [path.suffix for path in services.OUTPUT_DIR.iterdir()] == [".docx"]
