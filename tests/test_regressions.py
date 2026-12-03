import sqlite3
from pathlib import PureWindowsPath
from unittest.mock import Mock

from docx import Document
import pytest

from app import db, services
from app.models import ApplicationRequest
from app.utils import safe_filename


def test_filename_keeps_bangla_and_is_unique_for_repeated_names():
    name = "কাল্পনিক আবেদনকারী অরুণ"
    first, second = safe_filename(name), safe_filename(name)
    assert "কাল্পনিক_আবেদনকারী_অরুণ" in first
    assert first != second


def test_filename_handles_windows_device_names_and_long_input():
    names = ("CON", "NUL", "LPT1", "../long" * 150, "!!!")
    for name in names:
        filename = safe_filename(name)
        assert not PureWindowsPath(filename).is_reserved()
        assert PureWindowsPath(filename).name == filename
        assert len(filename.encode("utf-8")) <= 255
        assert filename.endswith(".docx")


def test_document_search_binds_the_search_term(monkeypatch):
    connection = Mock()
    connection.execute.return_value.fetchall.return_value = []
    monkeypatch.setattr(db, "get_connection", lambda path: connection)
    term = "O'Brien"

    assert db.search_documents(term) == []
    sql, parameters = connection.execute.call_args.args
    assert "?" in sql
    assert term not in sql
    assert parameters == (term,)


def test_document_search_handles_apostrophes_and_wildcards_literally(tmp_path):
    path = tmp_path / "search.db"
    db.init_db(path)
    target = db.save_document("O'Brien_100%", "one.docx", 1, db_path=path)
    db.save_document("OBrienX100X", "two.docx", 1, db_path=path)

    assert [record["id"] for record in db.search_documents("O'BRIEN", path)] == [target]
    assert [record["id"] for record in db.search_documents("_100%", path)] == [target]


def test_document_search_casefolds_and_normalizes_unicode(tmp_path):
    path = tmp_path / "unicode.db"
    db.init_db(path)
    target = db.save_document("Café রহমান", "unicode.docx", 1, db_path=path)

    assert [record["id"] for record in db.search_documents("CAFE\u0301 রহমান", path)] == [target]


def test_database_connection_closes_when_an_insert_fails(monkeypatch, tmp_path):
    path = tmp_path / "closing.db"
    db.init_db(path)
    connection = db.get_connection(path)
    monkeypatch.setattr(db, "get_connection", lambda path: connection)

    with pytest.raises(sqlite3.IntegrityError):
        db.save_document(None, "test.docx", 1, db_path=path)

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")


def test_word_render_preserves_literal_xml_characters(monkeypatch, tmp_path):
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path)
    context = services.build_context({
        "applicant_name": "Research & Development",
        "address": "<Suite 2> & Annex",
        "application_date": "2026-12-01",
        "is_priority": False,
        "remarks": "A < B & C > D",
        "items": [{"description": "A & B", "amount": 1.5}],
    })

    rendered = Document(services.render_document(context))
    paragraphs = [paragraph.text for paragraph in rendered.paragraphs]
    assert "Applicant Name: Research & Development" in paragraphs
    assert "Address: <Suite 2> & Annex" in paragraphs
    assert "Remarks: A < B & C > D" in paragraphs
    assert rendered.tables[0].cell(1, 0).text == "A & B"


def test_failed_word_save_removes_partial_file(monkeypatch, tmp_path):
    class FailingDocument:
        def __init__(self, template_path):
            pass

        def render(self, context, *, autoescape):
            pass

        def save(self, file):
            file.write(b"incomplete")
            raise OSError("write failed")

    monkeypatch.setattr(services, "DocxTemplate", FailingDocument)
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path)

    with pytest.raises(OSError, match="write failed"):
        services.render_document({"applicant_name": "Example"})

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("reference", [None, "YASS-123"])
def test_reference_paragraph_is_conditional_and_directly_below_the_name(monkeypatch, tmp_path, reference):
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path)
    context = services.build_context({
        "applicant_name": "Example",
        "address": "Example address",
        "application_date": "2026-12-01",
        "is_priority": False,
        "reference_number": reference,
        "items": [{"description": "Fee", "amount": 1}],
    })
    paragraphs = [
        paragraph.text for paragraph in Document(services.render_document(context)).paragraphs
    ]
    next_line = paragraphs.index("Applicant Name: Example") + 1
    if reference:
        assert paragraphs[next_line:next_line + 2] == ["Reference No: YASS-123", "Address: Example address"]
    else:
        assert paragraphs[next_line] == "Address: Example address"
        assert all("Reference No:" not in paragraph for paragraph in paragraphs)


@pytest.mark.parametrize(("fields", "code"), [({}, "BDT"), ({"currency": " usd "}, "USD"), ({"currency": "EUR"}, "EUR")])
def test_every_document_amount_includes_currency(monkeypatch, tmp_path, fields, code):
    monkeypatch.setattr(services, "OUTPUT_DIR", tmp_path)
    request = ApplicationRequest(
        applicant_name="Example", application_date="2026-12-01",
        items=[{"description": "Fee", "amount": "15.75"}, {"description": "Postage", "amount": 2}],
        **fields,
    )
    context = services.build_context(request.model_dump())
    table = Document(services.render_document(context)).tables[0]

    assert [table.cell(index, 1).text for index in range(1, 4)] == [
        f"{code} 15.75", f"{code} 2.00", f"{code} 17.75",
    ]
    assert context["total_display"] == "17.75"
