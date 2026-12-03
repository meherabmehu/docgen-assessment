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
