import os
import sqlite3
from contextlib import closing

import pytest

from app import db
from scripts import repair_legacy


def write_legacy_like_rows(tmp_path):
    database = tmp_path / "copy.db"
    db.init_db(database)
    db.save_document("output/.docx", "Synthetic Applicant", 0.30000000000000004, database)
    db.save_document("Already Correct", "output/correct.docx", 2.50, database)
    db.save_document("output/ambiguous.docx", "another/folder.docx", 10, database)
    return database


def test_dry_run_leaves_database_bytes_unchanged(tmp_path):
    database = write_legacy_like_rows(tmp_path)
    before = database.read_bytes()

    result = repair_legacy.repair(database)

    assert (result.candidates, result.repaired, result.subcent_amounts, result.backup) == (1, 0, 1, None)
    assert database.read_bytes() == before


def test_repair_swaps_only_confident_matches_and_is_idempotent(tmp_path):
    database = write_legacy_like_rows(tmp_path)
    before = db.list_documents(database)

    result = repair_legacy.repair(database, apply=True)
    expected = [*before[:2], before[2] | {"applicant_name": "Synthetic Applicant", "file_path": "output/.docx"}]

    assert result.repaired == 1
    assert result.backup.is_file()
    assert db.list_documents(result.backup) == before
    assert db.list_documents(database) == expected
    second_result = repair_legacy.repair(database, apply=True)
    assert second_result.candidates == second_result.repaired == 0
    assert second_result.backup is None


def test_repair_refuses_original_database_and_any_hard_link(monkeypatch, tmp_path):
    original = write_legacy_like_rows(tmp_path)
    monkeypatch.setattr(repair_legacy, "PROTECTED_DATABASE", original)
    alias = tmp_path / "alias.db"
    os.link(original, alias)

    for candidate in (original, alias):
        with pytest.raises(ValueError, match="disposable copy"):
            repair_legacy.repair(candidate, apply=True)


def test_repair_does_not_change_rows_when_the_transaction_aborts(tmp_path):
    database = write_legacy_like_rows(tmp_path)
    before = db.list_documents(database)
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("""
            CREATE TRIGGER fail_repair BEFORE UPDATE ON documents
            BEGIN
                SELECT RAISE(ABORT, 'repair rejected');
            END
        """)

    with pytest.raises(sqlite3.IntegrityError, match="repair rejected"):
        repair_legacy.repair(database, apply=True)

    assert db.list_documents(database) == before
    backup, = tmp_path.glob("*.before-repair-*.db")
    assert db.list_documents(backup) == before
