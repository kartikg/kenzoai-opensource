import importlib

import rag_store


def test_rag_store_register_and_delete(tmp_path, monkeypatch):
    db_path = tmp_path / "rag.db"
    monkeypatch.setattr(rag_store, "DB_PATH", str(db_path))
    rag_store.ensure_tables()
    stored = tmp_path / "doc.txt"
    stored.write_text("hello")
    doc_id = rag_store.register_document("doc.txt", str(stored), stored.stat().st_size)
    docs = rag_store.list_documents()
    assert docs and docs[0]["id"] == doc_id
    rag_store.register_hashes(doc_id, ["hash1", "hash2"])
    existing = rag_store.existing_hashes(["hash1", "hashX"])
    assert existing == {"hash1"}
    deleted = rag_store.delete_document(doc_id)
    assert deleted == doc_id
    assert rag_store.list_documents() == []
