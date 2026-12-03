# YASONTEC Technical Assessment
## Python Backend & AI Document Automation Developer

**Time allowed: 3 hours** from the start of your slot. Submit before your slot ends.

The assessment is self-paced. You may use documentation, Google and AI tools. However, you will be asked to **explain and modify your own code live** in the interview, so make sure you understand every change you submit.

There is more work here than most people can finish in 3 hours. **Prioritising well is part of the test.** A smaller amount of correct, well-explained work scores higher than a lot of half-working code.

---

## The situation

You have just joined a team that maintains an internal service called the **Application Document Generator**. It was written by a developer who has left. It receives applicant data as JSON, fills a Word template (`templates/application_template.docx`) using `docxtpl`, and records every generated document in SQLite.

The service is already used in production and has a real database (a copy is in `sample_data/legacy_documents.db`). Users are unhappy: it crashes, shows wrong numbers, and sometimes shows one person's information on another person's document.

Your job is exactly what you would do in your first week here:
**understand someone else's code, find and fix the problems, and extend it safely without losing existing data or breaking existing clients.**

### Project layout

```
app/
  main.py       FastAPI app and endpoints
  models.py     Request models (Pydantic)
  services.py   Builds the template context, renders the Word file, PDF conversion
  utils.py      Helper functions (totals, formatting, file names)
  db.py         SQLite storage
templates/
  application_template.docx   The Word template (docxtpl tags)
sample_data/
  *.json                      Example requests
  legacy_documents.db         Copy of the production database (old schema)
tests/                        Automated tests (several currently fail)
```

### Getting started

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload       # then open http://127.0.0.1:8000/docs
pytest
```

---

## Part 1: Understand the code (about 15 minutes)

Create `NOTES.md` and explain in 5 to 10 lines how a `/generate` request travels through the code until the Word file and the database record exist. Mention anything in the design that looks risky to you.

## Part 2: Find and fix the bugs (about 70 minutes)

Problems reported by users so far:

1. The server does not start.
2. The total on the document is too small.
3. Amounts lose their paisa: `2500.50` is shown as `2,500`.
4. The date on the document is wrong.
5. A request without an address crashes the server, although address is optional.
6. In `/documents`, the applicant name and the file path are mixed up.
7. Two applicants with Bangla names: the second document overwrites the first.
8. In the Word file, the **Amount** column of the fee table is empty.

**The users have not found every problem.** The code contains **more bugs that nobody has reported yet**. Some of them are dangerous. The tests and the sample data may help you, but not every bug has a test. Read the code carefully.

Rules:
- Fix each bug in a **separate Git commit** with a clear message.
- All tests in `tests/` must pass. **Do not change existing tests** to make them pass. Fix the code. You may add new tests, and you should add tests for any bug that had none.
- In `CHANGES.md`, write for every bug: **where** it was (file and function), **why** it happened (the root cause, not just the symptom), and **how** you fixed it.

## Part 3: Extend the service (about 80 minutes)

Do these in any order. Partial solutions receive partial marks, so explain in `CHANGES.md` what you finished and what you did not.

1. **Reference number (optional).** Add an optional `reference_number`. If provided, the Word document shows `Reference No: <value>` directly under the applicant name. If not provided, the line must not appear at all: no empty line, no "None". *This requires editing the Word template.*

2. **Currency.** Add an optional `currency` (default `"BDT"`). Every amount in the document, including the total, is shown with it, e.g. `BDT 1,500.00` or `USD 15.75`. Existing clients that never send `currency` must keep working, and the existing tests must still pass.

3. **Input validation.** Invalid requests must return HTTP 422 with a clear message, never HTTP 500 and never a document with nonsense in it. At minimum: `items` cannot be empty; every amount must be greater than 0; `application_date` must be a real date in `YYYY-MM-DD` format and cannot be in the future. Test with `sample_data/request_invalid.json`.

4. **Monthly report with a database migration.**
   - Store `application_date` for every new document.
   - The production database (`sample_data/legacy_documents.db`) uses the **old schema** without this column. When the app starts with an old database, it must upgrade the schema automatically **without losing any existing records**. For old records, use the date part of `created_at` as their application date.
   - Add `GET /reports/monthly?year=2026` that returns, for each month of that year: the month (`"2026-11"`), the number of documents, and the total amount. The grouping and summing must be done **in SQL** (not in a Python loop).
   - Test it: copy `sample_data/legacy_documents.db` to `documents.db`, start the app, generate one new document, and call the report.

5. **Download.** Add `GET /documents/{id}/download` that returns the generated `.docx`. Return HTTP 404 if the id does not exist or the file is missing.

### Bonus (only if everything else is done)

- **PDF:** let `/generate` optionally return a PDF too (a `convert_to_pdf` helper exists).
- **AI summary:** add a short "Summary" paragraph written by an LLM (OpenAI, Gemini, Claude or similar) from the applicant data. Read the API key from an environment variable, never from the code. If no key is set, use a simple fallback text so the service still works.
- **Data quality:** look carefully at the data already in `legacy_documents.db`. If you see a problem, describe it in `CHANGES.md` and, if you can, write a safe one-time script to repair it.

---

## How to submit

Before your slot ends, reply to the assessment email with:

1. A link to your **GitHub repository** (public, or invite the account named in the email). The commit history must show your work step by step.
2. `NOTES.md` and `CHANGES.md` in the repository.
3. One `.docx` generated from `sample_data/request_new_fields.json` (and a PDF if you did the bonus).
4. The JSON output of `GET /reports/monthly?year=2026` after the migration.
5. One honest line: which AI tools you used, if any, and for what.

Late submissions may not be evaluated. Good luck!
