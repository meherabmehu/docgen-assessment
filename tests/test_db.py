from app import db


def test_saved_record_has_correct_fields(tmp_path):
    db_file = tmp_path / "test.db"
    db.init_db(db_file)
    doc_id = db.save_document("Fictional Applicant Aster", "output/Fictional_Applicant_Aster.docx", 400.0, db_path=db_file)

    record = db.get_document(doc_id, db_path=db_file)
    assert record["applicant_name"] == "Fictional Applicant Aster"
    assert record["file_path"] == "output/Fictional_Applicant_Aster.docx"
    assert record["total_amount"] == 400.0


def test_list_documents_newest_first(tmp_path):
    db_file = tmp_path / "test.db"
    db.init_db(db_file)
    db.save_document("First", "a.docx", 1, db_path=db_file)
    db.save_document("Second", "b.docx", 2, db_path=db_file)

    records = db.list_documents(db_path=db_file)
    assert [r["applicant_name"] for r in records] == ["Second", "First"]
