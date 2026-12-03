# Assessment changes

## Reported bugs

| Bug | Where | Root cause | Implemented fix |
| --- | --- | --- | --- |
| Startup failure | `app/services.py`, module import | The distribution exports `docxtpl`. The code imported `docx_tpl`. | Import `DocxTemplate` from `docxtpl`. |
| Understated total | `app/utils.py`, `calculate_total()` | The loop stopped at `len(items) - 1`, omitting the last fee. | Sum every fee, including a single-item request. |
| Dropped paisa | `app/utils.py`, `format_amount()` | Conversion to `int` truncated any fractional part. | Format with grouping and exactly two decimal places. |
| Wrong date | `app/utils.py`, `format_date()` | `%M` prints minutes. | Use `%m` for the calendar month. |
| Missing address crash | `app/services.py`, `build_context()` | The request model supplied `None`, then the helper called `.strip()` on it. | Normalize omitted and null addresses to an empty display value. |
| Swapped names and paths | `app/db.py`, `save_document()` | The first two bound values were in the opposite order from the columns. | Bind each value to its own column for new records. Historical repair is an explicit separate operation. |
| Bangla filename overwrite | `app/utils.py`, `safe_filename()` | The ASCII-only sanitizer produced the same bare `.docx` for Bangla-only names. | Retain Unicode letters, marks and numbers in a bounded slug, then add a safe prefix and a fresh UUID. This also handles repeated names, slug collisions and Windows device names. |
| Empty amount cell | `templates/application_template.docx`, fee table in `word/document.xml` | The template used `item.amount_dispaly`. | Render `item.amount_display`, which the service actually provides. |

## Additional defects

| Finding | Where and root cause | Implemented fix |
| --- | --- | --- |
| SQL injection and broken searches for apostrophes | `app/db.py`, `search_documents()` interpolated a query string into SQL. SQL wildcard characters could also change a literal name search. | Bind the term and use literal substring matching. Regression tests check binding, apostrophes, percent signs and underscores. |
| Unicode case matching | `app/db.py`, `search_documents()` relied on SQLite's default case handling. | Normalize names to NFC and apply Unicode case folding through a deterministic SQLite function, including for decomposed accents. |
| Remarks carryover and concurrent context sharing | `app/services.py`, `build_context()` reused a mutable default and skipped assignment when remarks were omitted. | Build a fresh context, copy any supplied seed mapping, and assign optional fields on every request. |
| Binary floating-point artifacts | `app/utils.py`, `calculate_total()` added binary floats and could persist a value such as `0.30000000000000004`. | Parse request amounts as decimals, sum in decimal arithmetic, and convert at the existing numeric interface. Format from decimal text and round stored amounts to cents before SQL aggregation. |
| Monthly total overflow | `app/db.py`, `monthly_report()` summed integer cents, which raised an error when a month's valid document totals exceeded SQLite's signed 64-bit range. | Use SQLite's `TOTAL` aggregate on rounded cents. The response remains a JSON number, with floating-point precision for very large totals. A regression covers a month with 10,000 high-value documents. |
| Dropped XML characters | `app/services.py`, `render_document()` relied on the default rendering escape behavior. | Enable XML autoescaping and reject characters that Word XML cannot represent. Literal ampersands and angle brackets survive rendering. |
| Partial and orphaned output | `app/services.py`, `render_document()` wrote directly to the final path. `app/main.py`, `generate()` left the result on disk after an insert error. | Render through a unique sibling temporary file, publish it atomically after save, and remove the completed DOCX if the database write fails. |
| SQLite connection cleanup | `app/db.py` closed connections only after the successful statements. | Use closing contexts for every connection and transaction contexts for writes, so failures roll back and release the connection. |
| Invalid inputs and inconsistent validation responses | `app/models.py` accepted impossible and future dates, empty line-item arrays, nonpositive and non-finite amounts, and whitespace-only required text. Some failed in the renderer. Raw non-finite values also cannot be echoed in JSON error bodies. | Validate dates, fees and required fields before generation. Trim required text explicitly before checking it. Return safe HTTP 422 details with the field location, message and error type. |

## Mandatory features

- Optional `reference_number` renders directly under the applicant name. Paragraph-level template tags remove the line completely when omitted.
- Optional `currency` defaults to `BDT`. Codes are trimmed, normalized to uppercase, and checked against a local snapshot of the current ISO 4217 list. Every fee and total in Word includes the code and two decimals. The existing `/generate` response retains its unprefixed formatted `total`. [ISO 4217 maintenance agency](https://www.six-group.com/en/products-services/financial-information/market-reference-data/data-standards.html)
- Required names and fee descriptions must contain text. Fee amounts must be positive and finite and fit two decimal places and the supported monetary range. `application_date` is a real canonical `YYYY-MM-DD` date on or before the server's local calendar date. Validation errors leave the output directory and document rows untouched.
- FastAPI initializes the schema during its lifespan startup. SQLite obtains a write reservation before inspecting or modifying the schema. The transaction adds `application_date` where needed, backfills it from the first ten characters of `created_at`, and indexes it. Existing IDs, names, paths, totals and timestamps are preserved. New API records store the actual application date.
- `GET /reports/monthly?year=2026` returns twelve month objects with `month`, `document_count`, and `total_amount`. SQLite groups by application month, counts records, and sums amounts rounded to cents. Months without records have zero counts and totals.
- Monthly totals are **nominal amounts**. BDT and USD figures can appear in the same sum. The service keeps the required monthly response shape and applies no exchange rates. The legacy schema has no currency information.
- `GET /documents/{id}/download` serves a DOCX attachment and returns 404 for missing records or files. The path must be inside the output directory both before and after resolution. Absolute outside paths, parent traversal, and symlinks resolving outside the output directory are excluded.

## Legacy data and bonuses

- The supplied production copy had six rows, all showing the swapped name/path signature. One effective path used the bare `.docx` basename. The supplied output folder contained none of the corresponding files. All six timestamp prefixes were valid and one stored total contained a sub-cent floating-point artifact. Original fee line items are absent, so historical omitted fees cannot be reconstructed.
- `scripts/repair_legacy.py` defaults to a read-only dry run. `--apply` requires a disposable database. It rejects the supplied path and hard links to it, takes a checked SQLite backup, swaps only confidently identified rows, and applies the changes in one transaction. Reports contain counts only. A separate copy of the actual legacy database yielded six candidates, six repaired on apply, and zero on repeat. Totals and other historical fields were preserved.
- An optional `include_summary` flag adds a Summary paragraph. When `OPENAI_API_KEY` is set, the OpenAI Responses API supplies wording with placeholders from a fixed generic prompt. Count, currency, amount and priority are substituted locally. The provider request contains no applicant data. Missing credentials, request timeouts, HTTP errors and unusable responses use the same deterministic local text. The provider success and failure paths were tested with mocked HTTP responses. No live credential was used. `OPENAI_SUMMARY_MODEL` can override the default model. [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)
- An optional `include_pdf` flag adds `pdf_path` to the generation response. Use `?format=pdf` on the download route to fetch it. The converter uses LibreOffice if available. On an interactive Windows workstation, set `DOCGEN_WORD_PDF=1` to enable the isolated desktop Word fallback when LibreOffice is absent. Conversion has a timeout and cleans its staging directory. If it fails or no converter is available, `pdf_path` is null and the DOCX remains available. Actual Word conversion and HTTP delivery produced a one-page PDF that the Windows PDF engine opened. LibreOffice delivery was tested with a simulated converter. Desktop Word is for local use because Microsoft does not support unattended Office automation as an application server dependency. [Microsoft Office automation guidance](https://learn.microsoft.com/en-us/office/client-developer/integration/considerations-unattended-automation-office-microsoft-365-for-unattended-rpa)

## Running and verifying

Run setup and tests from the repository root on Windows with Python 3.12.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app
.\.venv\Scripts\python.exe -m pytest
```

If the Windows temporary directory is restricted, pass a fresh workspace-local path with `pytest --basetemp`. For migration verification, start with a disposable copy of the supplied database named `documents.db`. For the optional repair, run `python scripts/repair_legacy.py <copy.db>` for a dry run and append `--apply` to make the backed-up repair. The supplied production copy must stay local.

- All 12 original tests retain their logic and assertions. Public test and fixture values use fictional applicant details. The complete suite passed the 12 original and 63 new tests, with zero failures or skips. Regression coverage includes all seven sample requests, date and amount boundaries, XML and Unicode, concurrent requests, connection and write failures, migration rollback and repetition, monthly totals, download confinement, and optional summary and PDF behavior.
- A real loopback server migrated six existing records, generated one new document, and returned 12 report rows covering seven records. Restarting kept the same records and report. The submission DOCX contained the applicant fields and reference, two correctly formatted USD fees, and the USD 40.75 total. The private local artifacts are `submission/application_new_fields.docx`, `submission/monthly_report_2026.json`, and `submission/application_new_fields.pdf`.
- The database checksum matched the initial audit. The original copy, disposable databases, generated files and submission artifacts are excluded from Git.

## Deployment limitations

The API assumes trusted callers and defines no per-applicant authorization. Deploy it behind appropriate access controls and keep the output directory app-owned. Filesystem publication and a SQLite commit span two systems, so a process or machine crash between them can still require reconciliation. The assessment README remains unchanged.

## Public Git history

The public history replays the original changes in order with fictional applicant values in fixtures and tests. The commit timestamps record this replay. The original repository metadata was backed up locally.

## AI disclosure

I used OpenAI Codex for environment setup, code audit, implementation, tests, documentation, and local verification.
