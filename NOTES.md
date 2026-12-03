FastAPI validates the `/generate` JSON against `ApplicationRequest` and its nested `Item` models, then `generate()` dumps the model to a dictionary.
`build_context()` cleans applicant fields, formats the date and fee amounts, and builds the item rows and total that the Word template uses.
`render_document()` fills the Word template with docxtpl and writes the resulting `.docx` to `output/` using a name derived from the applicant.
`save_document()` then inserts the applicant name, path, total, and creation timestamp into SQLite, and the API returns the record ID, path, and displayed total.
The import in `services.py` currently blocks startup. Once imported, the shared context dictionary can carry remarks into another applicant's document.
Name-derived filenames can collide, and a failed database insert can leave a document on disk without a corresponding record.
The SQLite insert swaps the name and path bindings, and `/documents` builds its search query from unbound input.
Optional addresses and invalid dates can fail during context building, and floating-point fee arithmetic can lose monetary precision.
