import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from app import db


def create_legacy_database(path):
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("""
            CREATE TABLE documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                applicant_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                total_amount REAL NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        record = (17, "Historical Applicant", "output/historical.docx", 35.25, "2026-03-02T13:00:00")
        conn.execute("INSERT INTO documents VALUES (?, ?, ?, ?, ?)", record)
        return record


def test_fresh_database_stores_new_application_date(tmp_path):
    path = tmp_path / "fresh.db"
    db.init_db(path)
    assert db.list_documents(path) == []

    doc_id = db.save_document("New Applicant", "output/new.docx", 2.25, path, application_date="2026-01-02")
    assert db.get_document(doc_id, path)["application_date"] == "2026-01-02"


def test_legacy_migration_is_idempotent_and_preserves_original_values(tmp_path):
    path = tmp_path / "documents.db"
    original = create_legacy_database(path)

    with ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(db.init_db, [path, path]))

    record = db.get_document(17, path)
    assert tuple(record[key] for key in ("id", "applicant_name", "file_path", "total_amount", "created_at")) == original
    assert record["application_date"] == "2026-03-02"
    doc_id = db.save_document("New Applicant", "new.docx", 2, path, application_date="2026-02-01")
    assert doc_id == 18
    db.init_db(path)
    assert len(db.list_documents(path)) == 2
    assert db.get_document(doc_id, path)["application_date"] == "2026-02-01"


def test_failed_legacy_backfill_rolls_back_the_schema_change(tmp_path):
    path = tmp_path / "documents.db"
    original = create_legacy_database(path)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("""
            CREATE TRIGGER reject_backfill BEFORE UPDATE ON documents
            BEGIN
                SELECT RAISE(ABORT, 'backfill rejected');
            END
        """)

    with pytest.raises(sqlite3.IntegrityError, match="backfill rejected"):
        db.init_db(path)

    with closing(sqlite3.connect(path)) as conn:
        columns = [row[1] for row in conn.execute("PRAGMA table_info(documents)")]
        assert "application_date" not in columns
        assert conn.execute("SELECT * FROM documents").fetchall() == [original]


def test_monthly_aggregation_uses_application_date_and_includes_empty_months(tmp_path):
    path = tmp_path / "documents.db"
    create_legacy_database(path)
    db.init_db(path)
    for value, day in [(0.1, "2026-01-01"), (0.2, "2026-01-31"), (2.75, "2026-12-31"), (9, "2025-12-31")]:
        db.save_document("Example", "output/new.docx", value, path, application_date=day)

    report = db.monthly_report(2026, path)
    assert [entry["month"] for entry in report] == [f"2026-{month:02d}" for month in range(1, 13)]
    assert report[0] == {"month": "2026-01", "document_count": 2, "total_amount": 0.3}
    assert report[1] == {"month": "2026-02", "document_count": 0, "total_amount": 0}
    assert report[2] == {"month": "2026-03", "document_count": 1, "total_amount": 35.25}
    assert report[11] == {"month": "2026-12", "document_count": 1, "total_amount": 2.75}


def test_monthly_total_does_not_overflow_when_rounded_cents_exceed_int64(tmp_path):
    path = tmp_path / "documents.db"
    db.init_db(path)
    record = ("Example", "output/new.docx", 9_990_000_000_000, "2026-01-01", "2026-01-01")
    with closing(db.get_connection(path)) as conn, conn:
        conn.executemany(
            "INSERT INTO documents (applicant_name, file_path, total_amount, created_at, application_date) "
            "VALUES (?, ?, ?, ?, ?)",
            (record for _ in range(10_000)),
        )

    assert db.monthly_report(2026, path)[0] == {
        "month": "2026-01", "document_count": 10_000, "total_amount": 99_900_000_000_000_000,
    }
