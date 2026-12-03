FastAPI validates the `/generate` JSON with `ApplicationRequest` and its nested `Item` models before the handler runs.
`build_context()` creates a request-local dictionary with applicant fields, a display date, fee rows, and the decimal-based total.
`render_document()` fills the Word template with escaped text and moves the completed DOCX into `output/` under a unique filename.
`save_document()` inserts the applicant name, path, total, creation timestamp, and application date before the API returns the document ID.
The original shared context and name-derived filenames could carry remarks across requests or overwrite another applicant's document.
Writing a file and committing a SQLite row are separate operations. A failed insert removes the generated file, while a process crash still needs reconciliation.
Startup backfills application dates in one transaction, and existing nominal fee values can represent different currencies.
The list and download routes assume an internal deployment with upstream access control for applicant records and documents.
