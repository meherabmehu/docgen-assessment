# Assessment changes

See [RUNBOOK.md](RUNBOOK.md) for setup, API examples, and reproducible checks. [NOTES.md](NOTES.md) describes the original request flow. Commit IDs below refer to the [public main history](https://github.com/meherabmehu/docgen-assessment/commits/main).

## Reported defects

### 1. Startup failed during import · `d95cbf4`

`app/services.py` imported `DocxTemplate` from `docx_tpl` when the module loaded. The installed package exposes `docxtpl`, so importing the FastAPI app raised `ModuleNotFoundError` before any route or database initialization could run. Fixing the import also unblocked the context and template tests that depended on this module. The startup integration test and a Uvicorn loopback request to `GET /health` both returned 200.

### 2. The total omitted the last fee · `2684d1b`

`app/utils.py` → `calculate_total()` used an iteration bound ending before the final item. A one-item request therefore produced a zero total, even though its fee row still displayed the item. Summing every item establishes one value for both rendering and persistence. The original total test covers multiple items, and the sample request integration tests compare the fee rows, displayed total, and stored amount.

### 3. Amounts lost paisa · `e48bcdd`

`app/utils.py` → `format_amount()` converted amounts to `int` before formatting, which truncated the fraction. The display helper now applies grouping and exactly two decimals. It keeps formatting separate from calculation so callers still have a numeric value to persist. The original tests cover fractional and whole amounts, and the integration tests check both the fee cells and total cell.

### 4. Dates displayed the wrong month · `60f2581`

`app/utils.py` → `format_date()` used `%M`, which means minutes. An ISO date parsed at midnight could then display a month of `00`. The helper now uses the calendar month directive `%m`. Date validation stays at the request boundary and storage keeps the canonical date. The original formatter test checks `2026-12-03` → `03/12/2026`, and generated documents are checked against their input dates.

### 5. Missing addresses crashed rendering · `3b0acd2`

`app/services.py` → `build_context()` called `.strip()` on an optional address. Pydantic supplied `None` when it was absent, so a valid request failed before rendering. Normalizing absent and null values to empty text preserves the optional field and the template’s existing address label. The original context test covers null, and the API tests cover omission and explicit null.

### 6. Applicant names and paths were swapped · `0d3e99e`

`app/db.py` → `save_document()` bound the path and name in reverse column order. Reads returned those stored values, which confused listing, made name searches unreliable, and prevented the stored path from identifying the generated file. The insert now binds each field to its own column. The original DB tests verify the stored fields and list order. The automatic date migration preserves the historical fields, and the optional repair handles confirmed old swaps separately.

### 7. Bangla applicants could overwrite each other’s documents · `96e86dc`

`app/utils.py` → `safe_filename()` removed everything outside ASCII letters and digits, so distinct Bangla names could both produce `.docx`. `app/services.py` → `render_document()` then wrote both requests to the same path. The filename now combines a bounded Unicode slug, a Windows-safe prefix, and a fresh UUID. A Unicode slug keeps names readable, while uniqueness still needs its own identifier because repeated names and equivalent slugs can collide. Tests cover Bangla, reserved Windows names, long input, and eight concurrent requests sharing a name.

### 8. The Word Amount column was blank · `57e0a72`

`templates/application_template.docx` → fee row in `word/document.xml` requested `item.amount_dispaly`, while `app/services.py` → `build_context()` supplied `amount_display`. Rendering an undefined variable left the cell blank. Correcting the template key keeps the data contract explicit and preserves the existing table loop. The original template test checks context coverage, and generated documents are opened to verify every fee and the total.

## Additional defects

### Search input was SQL syntax · `a4aac9d`

`app/db.py` → `search_documents()` interpolated the incoming name into SQL. An ordinary apostrophe could break the query, and characters such as percent and underscore changed matching behavior. Bound parameters let SQLite parse the statement separately from user data. Literal substring matching also preserves the expected behavior for names with those characters. Tests inspect the parameter binding and exercise apostrophes and literal wildcard characters.

### Case-insensitive search was limited by SQLite’s default behavior · `0882c06`

`app/db.py` → `search_documents()` originally relied on SQLite’s default name comparison. Equivalent accented names in different case or Unicode composition could fail to match. The connection registers a deterministic function that normalizes to NFC and applies Unicode case folding. Tests exercise an accented name with a decomposed equivalent. This is literal substring search, with a scan cost as the table grows.

### Remarks could leak between requests · `fede50b`

`app/services.py` → `build_context()` reused a mutable argument default and assigned remarks only when present. Python creates default arguments once, so later calls could reuse the same dictionary. An omitted remark could appear in another applicant’s document, and concurrent requests could mutate shared fields during rendering. Each call now builds its own mapping and assigns optional values explicitly. The original isolation test checks omitted remarks, and the concurrent API test verifies the actual files and persisted totals for each request.

### Binary floating-point addition produced money artifacts · `f6ae0d8`

`app/utils.py` → `calculate_total()` added binary floats, and `app/models.py` originally accepted them directly. Values such as `0.1` and `0.2` cannot be represented exactly in binary, so the error could reach stored totals. Converting decimal strings and adding them as `Decimal` keeps decimal fee arithmetic exact for the supported input range. The numeric return interface and existing SQLite `REAL` column are retained for compatibility. The original precision regression checks the `0.1 + 0.2` case. The storage and JSON interfaces still have floating-point limits at large magnitudes.

### Unescaped XML changed legitimate applicant text · `3ffe311`, `86af677`

`app/services.py` → `render_document()` invoked docxtpl without autoescaping. Special characters could be interpreted as XML, which changed rendered text. Enabling autoescaping preserves ampersands and angle brackets, and Pydantic rejects control characters that Word XML cannot represent. The rendering test reads the DOCX back and compares the literal values. The API tests verify that invalid Word characters produce 422.

### Failed writes could leave partial or orphaned files · `519a144`

`app/services.py` → `render_document()` saved directly to the final path, and `app/main.py` → `generate()` committed SQLite after that save. A failed write could leave a partial file, and a failed insert could leave a completed file with no row. Rendering to a unique sibling temporary file and replacing the final path prevents readers from seeing a partially written DOCX. The route removes the completed DOCX if the insert fails. Tests simulate a partial Word save and an insert failure. Filesystem publication and SQLite still span two systems, so a process or machine crash between them can leave work for reconciliation.

### SQLite connections could stay open after an exception · `93e5d6a`

The original `app/db.py` helpers closed connections only after successful statements. An exception could skip cleanup and retain a connection or lock. The code now uses transaction contexts for writes and an explicit closing context for connection lifetime. A regression induces an integrity error and verifies that the connection is closed.

### Invalid requests reached business logic · `86af677`, `3efe4be`

`app/models.py` allowed empty fee lists, impossible or future dates, non-finite or nonpositive fees, and blank required fields. Formatting and date parsing in `app/services.py` could then throw exceptions or produce unusable documents. Validation now happens before the route creates a file or writes SQLite. It checks canonical dates, representable Word text, normalized nonblank required text, positive finite amounts with up to two decimal places, and amount bounds. The handler in `app/main.py` returns 422 with location, error type, and message. Excluding raw inputs keeps non-finite numbers out of the error JSON. Tests cover the supplied invalid fixture, leap days, current and future dates, blank fields, and raw non-finite values and assert that invalid requests leave no file or row.

### Integer cents could overflow a monthly SQL total · `1de0909`

The first implementation of `app/db.py` → `monthly_report()` used an integer sum of rounded cents. A sufficiently large month could exceed SQLite’s signed 64-bit range and make the report fail. SQLite’s floating-point `TOTAL` now aggregates the per-record rounded cents in SQL and the result is divided by 100. The response shape stays the same and very large totals have floating-point precision. A regression covers 10,000 high-value documents and the existing tests cover ordinary fractional amounts and empty months.

## Mandatory features and trade-offs

- **Reference number** · `33b1988`. The optional field is validated as nonblank Word text when supplied. The template uses paragraph-level docxtpl tags so the whole line appears immediately below the applicant name when present and disappears when absent. Tests check adjacency in both cases.
- **Currency** · `ea630aa`, `1569ff5`. The default is BDT. Codes are trimmed, uppercased, and checked against a local snapshot of ISO 4217. Every fee and the total in the DOCX show the code and two decimal places. The existing `/generate` `total` remains an unprefixed formatted string. Tests cover BDT by omission, USD, EUR, and invalid input. [ISO 4217 maintenance agency](https://www.six-group.com/en/products-services/financial-information/market-reference-data/data-standards.html)
- **Startup migration** · `41bb705`. FastAPI's lifespan calls `init_db()`. `BEGIN IMMEDIATE` reserves the write transaction before inspecting the schema, so two workers cannot both decide to add the column. The migration adds `application_date` when missing, backfills null values from `substr(created_at, 1, 10)`, and creates the index if absent. The transaction keeps schema change and backfill together. Tests cover fresh initialization, concurrent and repeated initialization, ID preservation, and rollback when an update is rejected.
- **Monthly reporting** · `4bd4581`, `1de0909`. `GET /reports/monthly?year=2026` returns twelve entries containing `month`, `document_count`, and `total_amount`. The date predicate uses the indexed ISO date, SQLite groups and counts matching records, and a calendar join supplies empty months. Aggregating in SQL avoids transferring every row to Python. New documents are grouped by their requested application date. The small response preserves a nominal mixed-currency total, and the database does not record currency per document or apply exchange rates.
- **Document download** · `abd5270`. `GET /documents/{id}/download` returns a Word attachment with the matching MIME type. Unknown records and missing files return 404. Lexical containment rejects absolute outside paths and parent traversal before access, and the resolved-path check rejects links leading outside the output directory. A valid stored output-relative path still works. The API tests verify attachment bytes, headers, and outside-path rejection. Deployment-level access control still protects which applicant records a caller may retrieve.
- **Statement layout** · `edf0c8a`. The template uses tighter applicant detail spacing, a wider description column, right-aligned amounts, and bold header and total rows. The reference markers and fee loop remain in place. The submitted DOCX and PDF were regenerated through the API from the fictional request and checked for layout and content.

## Bonus features and evidence

### Legacy data quality · `ea072cb`

The supplied database had six rows with the name/path swap signature. One effective path ended in a bare `.docx`, and one amount contained a sub-paisa precision artifact. The copy contained no historical fee line items, so missing fees could not be reconstructed. `scripts/repair_legacy.py` previews candidates read-only, rejects the supplied file and its hard links, and only swaps rows with a plausible old output path in the name column and a name-like value in the path column. Apply mode takes a checked SQLite backup before a transactional update. On a disposable copy, dry run found six candidates, apply corrected six, and a repeat changed zero. The amount artifact and other historical fields were preserved.

### PDF conversion · `636046b`

`include_pdf` requests conversion after the DOCX and SQLite row exist. `convert_to_pdf()` isolates converter output, imposes a timeout, checks the PDF boundary markers, then publishes the completed file. Install LibreOffice for its headless converter, or enable the opt-in desktop Word path for a local interactive Windows run. Missing or failed conversion yields a null `pdf_path` and leaves the DOCX available. Live Word conversion and HTTP download produced a one-page PDF opened by the Windows PDF engine. The suite simulates LibreOffice output and timeout. Desktop Word automation is specific to local evaluation. [Microsoft Office automation guidance](https://learn.microsoft.com/en-us/office/client-developer/integration/considerations-unattended-automation-office-microsoft-365-for-unattended-rpa)

### AI summary · `fb0c4b4`

`include_summary` enables a conditional Word paragraph. The OpenAI Responses request uses a fixed generic prompt with two placeholders. Count, currency, amount and priority are filled locally, so the provider request carries no applicant details. An invalid response, timeout, HTTP failure or missing key produces deterministic wording. The no-key fallback was verified through the live API. The provider success and failure cases were exercised with mocked HTTP responses. No live provider key was used. [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)

## Verification and submission

The suite passed **75 tests**, including all 12 original tests. They remain useful as regression evidence because their logic and assertions were preserved when public fixtures were anonymized. New coverage checks SQLite migration, all seven sample requests, Word content, filename uniqueness, concurrent request isolation, SQL parameter binding, failed writes and transfers. [RUNBOOK.md](RUNBOOK.md)

A live loopback run migrated six records, generated the new-fields request, and retained seven rows after restart. The saved 2026 monthly JSON matched the live response byte-for-byte. Each month’s count and nominal total was independently checked against the migrated rows. The DOCX and the one-page Word-generated PDF show the fictional applicant and reference, application date, two USD fees, and the USD 40.75 total. The data and three submission artifacts are kept locally.

The API assumes trusted callers. The service has no per-applicant authorization, and the output directory must be app-owned. Deploy behind suitable access controls. The legacy production copy remained unchanged during testing.

## Public history and AI disclosure

The public history replays the original changes in order using fictional fixture and test values. Its timestamps record that replay. The original Git metadata is backed up locally. The original assessment README is unchanged.

I used OpenAI Codex for setup, debugging, implementation, regression tests, documentation, confidentiality review, and artifact verification.
