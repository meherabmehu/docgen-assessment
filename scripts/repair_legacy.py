"""Inspect or repair confidently identified legacy name/path swaps on a copy."""

import argparse
import math
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkstemp


PROTECTED_DATABASE = Path(__file__).resolve().parents[1] / "sample_data" / "legacy_documents.db"
_LEGACY_PATH = re.compile(r"output[/\\][a-z0-9_]*\.docx", re.IGNORECASE | re.ASCII)


@dataclass(frozen=True)
class RepairResult:
    candidates: int
    repaired: int
    subcent_amounts: int
    backup: Path | None = None


def _looks_swapped(name_column, path_column):
    return (
        isinstance(name_column, str)
        and _LEGACY_PATH.fullmatch(name_column) is not None
        and isinstance(path_column, str)
        and any(character.isalpha() for character in path_column)
        and not path_column.strip().lower().endswith(".docx")
        and not any(character in path_column for character in ("/", "\\", "\0"))
    )


def _backup_database(path):
    descriptor, name = mkstemp(prefix=f"{path.stem}.before-repair-", suffix=".db", dir=path.parent)
    os.close(descriptor)
    backup_path = Path(name)
    try:
        # A separate read connection can snapshot while the repair holds a write reservation.
        with (
            closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(backup_path)) as backup,
        ):
            source.backup(backup)
            if backup.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("backup integrity check failed")
    except Exception:
        backup_path.unlink(missing_ok=True)
        raise
    return backup_path


def repair(database: Path, *, apply: bool = False) -> RepairResult:
    path = database.resolve(strict=True)
    if path == PROTECTED_DATABASE.resolve() or (
        PROTECTED_DATABASE.exists() and path.samefile(PROTECTED_DATABASE)
    ):
        raise ValueError("choose a disposable copy, not the supplied legacy database")

    mode = "rw" if apply else "ro"
    with closing(sqlite3.connect(path.as_uri() + f"?mode={mode}", uri=True)) as conn, conn:
        if apply:
            conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute("SELECT id, applicant_name, file_path, total_amount FROM documents").fetchall()
        candidate_ids = [doc_id for doc_id, name, file_path, _ in rows if _looks_swapped(name, file_path)]
        subcent_amounts = sum(
            isinstance(amount, (int, float)) and math.isfinite(amount) and amount != round(amount, 2)
            for _, _, _, amount in rows
        )
        if not apply or not candidate_ids:
            return RepairResult(len(candidate_ids), 0, subcent_amounts)

        backup_path = _backup_database(path)
        conn.executemany(
            "UPDATE documents SET applicant_name = file_path, file_path = applicant_name WHERE id = ?",
            ((doc_id,) for doc_id in candidate_ids),
        )
        return RepairResult(len(candidate_ids), len(candidate_ids), subcent_amounts, backup_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="path to a disposable database copy")
    parser.add_argument("--apply", action="store_true", help="create an adjacent backup and repair matching rows")
    args = parser.parse_args()
    try:
        result = repair(args.database, apply=args.apply)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"Repair stopped: {exc}\n")

    print(f"Confident swap candidates: {result.candidates}")
    print(f"Rows repaired: {result.repaired}")
    print(f"Totals with sub-cent precision preserved: {result.subcent_amounts}")
    if result.backup is not None:
        print(f"Backup: {result.backup}")
    elif not args.apply:
        print("Dry run. Use --apply on a disposable copy to repair candidates.")


if __name__ == "__main__":
    main()
