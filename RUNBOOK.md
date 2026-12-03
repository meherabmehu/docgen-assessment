# Run and verify the implementation

[README.md](README.md) preserves the assessment brief. [CHANGES.md](CHANGES.md) explains the decisions and verification behind the implementation.

## Start on a clean checkout

Run from the repository root with Python 3.12. The app creates an ignored `documents.db` at startup and writes generated documents to the ignored `output/` directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On POSIX, use `.venv/bin/python` in place of the Windows interpreter path. Open `http://127.0.0.1:8000/docs` for the interactive API schema.

## Generate and download a statement

In a second PowerShell window, try a fictional request dated today. The date must be on or before the server’s local calendar date.

```powershell
$base = 'http://127.0.0.1:8000'
$payload = @{
    applicant_name = 'Example Applicant'
    address = '100 Example Lane, Fictional District'
    application_date = Get-Date -Format 'yyyy-MM-dd'
    reference_number = 'EXAMPLE-001'
    currency = 'USD'
    items = @(
        @{ description = 'Application fee'; amount = 15.00 }
        @{ description = 'Express processing'; amount = 25.75 }
    )
}
Invoke-RestMethod "$base/health"
$generated = Invoke-RestMethod "$base/generate" -Method Post -ContentType 'application/json' -Body ($payload | ConvertTo-Json -Depth 5)
$generated
Invoke-RestMethod "$base/documents?name=Example%20Applicant"
Invoke-WebRequest "$base/documents/$($generated.id)/download" -UseBasicParsing -OutFile 'output/example.docx'
Invoke-RestMethod "$base/reports/monthly?year=$((Get-Date).Year)"
```

The generated response contains `id`, `file_path`, and `total`. The example’s displayed Word total is `USD 40.75`. Omit `currency` for BDT and omit `reference_number` to remove its paragraph. A plain `GET /documents` returns all records newest first. Invalid requests return 422, and a missing record or file returns 404 on download. The report returns twelve month entries with nominal totals, including zeros for empty months.

Use the fictional examples in `sample_data/` to exercise the supplied cases. For example, send `sample_data/request_invalid.json` unchanged to `POST /generate` to see the field-level date and amount errors.

## Tests and migration

```powershell
.\.venv\Scripts\python.exe -m pytest -ra
.\.venv\Scripts\python.exe -m pytest -q tests/test_migration.py tests/test_legacy_repair.py
```

If the default Windows temporary directory is restricted, use a fresh workspace-local directory with `--basetemp`. The migration tests create synthetic old-schema and current databases. They exercise concurrent startup, repeat startup, a failed backfill, and SQL reporting. No private database is needed to run the suite.

With a separately authorized legacy copy, use a disposable checkout, place the copy at `documents.db`, and start Uvicorn. The first startup adds and backfills `application_date`. Subsequent startups keep existing values. For the optional name/path repair, preview an explicit copy and use `--apply` when the preview matches the expected candidates.

```powershell
.\.venv\Scripts\python.exe scripts/repair_legacy.py .\legacy-copy.db
.\.venv\Scripts\python.exe scripts/repair_legacy.py .\legacy-copy.db --apply
```

The repair writes a checked backup next to the copy before making changes. Keep the supplied production database, copies, and generated responses out of Git.

## Optional request fields

- `include_pdf: true` adds a `pdf_path` response field. The service uses LibreOffice if `soffice` or `libreoffice` is available. For a local interactive Windows run, set `$env:DOCGEN_WORD_PDF = '1'` before starting Uvicorn to opt into the desktop Word fallback when LibreOffice is absent. Download the generated PDF with `GET /documents/{id}/download?format=pdf`. A null `pdf_path` means conversion was unavailable or failed, and the DOCX is still available.
- `include_summary: true` renders a summary with deterministic text by default. An environment-provided `OPENAI_API_KEY` enables an optional generic wording request, and `OPENAI_SUMMARY_MODEL` can override the default model. Applicant facts are substituted locally. Leave the key unset to reproduce the deterministic offline path.

The application is intended for a trusted evaluation environment. Bind to loopback for local runs, and apply deployment access controls before exposing applicant records to other users.
