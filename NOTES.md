In the original service, FastAPI decoded `POST /generate` through the Pydantic `ApplicationRequest` and nested `Item` models.
`generate()` dumped the model to a dictionary and passed it to `build_context()` for applicant fields, display dates, fee rows, and totals.
`render_document()` filled the DOCX template with docxtpl and saved it to `output/` under a filename derived from the applicant name.
`save_document()` inserted a SQLite row after rendering, then `generate()` returned the row ID, file path, and formatted total.
`build_context()` reused a mutable default dictionary, so an omitted remark could inherit text from a previous request.
`GET /documents` read the stored fields as written and passed name filters to SQL built directly from user input.
The fee loop excluded the last item, binary floats could introduce rounding artifacts, and integer formatting discarded paisa.
The ASCII-only filename rule could collapse distinct Bangla names to the same path and overwrite an earlier document.
The file save preceded the database insert, so a write failure could leave a document on disk with no corresponding row.
