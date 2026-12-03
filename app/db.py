"""Very small SQLite layer that keeps a record of every generated document."""

import sqlite3
import unicodedata
from contextlib import closing
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "documents.db"


def _casefold(value):
    return unicodedata.normalize("NFC", value).casefold()


def get_connection(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    try:
        conn.row_factory = sqlite3.Row
        conn.create_function("casefold", 1, _casefold, deterministic=True)
    except Exception:
        conn.close()
        raise
    return conn


def init_db(db_path=None):
    with closing(get_connection(db_path)) as conn, conn:
        # Serialize startup migrations, including the schema check, across workers.
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                applicant_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                total_amount REAL NOT NULL,
                created_at TEXT NOT NULL,
                application_date TEXT NOT NULL
            )
            """
        )
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(documents)")}
        if "application_date" not in columns:
            conn.execute("ALTER TABLE documents ADD COLUMN application_date TEXT")
        conn.execute(
            "UPDATE documents SET application_date = substr(created_at, 1, 10) "
            "WHERE application_date IS NULL"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS documents_application_date_idx ON documents (application_date)"
        )


def save_document(applicant_name, file_path, total_amount, db_path=None, *, application_date=None):
    """Insert a record and return its new id."""
    created_at = datetime.now().isoformat()
    with closing(get_connection(db_path)) as conn, conn:
        cur = conn.execute(
            "INSERT INTO documents (applicant_name, file_path, total_amount, created_at, application_date) "
            "VALUES (?, ?, ?, ?, ?)",
            (applicant_name, file_path, total_amount, created_at, application_date or created_at[:10]),
        )
        return cur.lastrowid


def list_documents(db_path=None):
    """Return all document records, newest first."""
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute("SELECT * FROM documents ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def search_documents(name, db_path=None):
    """Return records whose applicant name contains `name` (case-insensitive)."""
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute(
            "SELECT * FROM documents WHERE instr(casefold(applicant_name), casefold(?)) > 0 ORDER BY id DESC",
            (name,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_document(doc_id, db_path=None):
    with closing(get_connection(db_path)) as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    return dict(row) if row else None


def monthly_report(year, db_path=None):
    """Count documents and sum nominal amounts in cents, including empty months."""
    year_text = f"{year:04d}"
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute(
            """
            WITH RECURSIVE month_numbers(number) AS (
                VALUES (1)
                UNION ALL
                SELECT number + 1 FROM month_numbers WHERE number < 12
            ),
            calendar AS (
                SELECT printf('%s-%02d', :year, number) AS month FROM month_numbers
            ),
            totals AS (
                SELECT substr(application_date, 1, 7) AS month,
                       count(*) AS document_count,
                       sum(cast(round(total_amount * 100) AS INTEGER)) / 100.0 AS total_amount
                FROM documents
                WHERE application_date BETWEEN :start AND :end
                GROUP BY substr(application_date, 1, 7)
            )
            SELECT calendar.month, coalesce(totals.document_count, 0) AS document_count,
                   coalesce(totals.total_amount, 0.0) AS total_amount
            FROM calendar LEFT JOIN totals USING (month)
            ORDER BY calendar.month
            """,
            {"year": year_text, "start": f"{year_text}-01-01", "end": f"{year_text}-12-31"},
        ).fetchall()
    return [dict(row) for row in rows]
