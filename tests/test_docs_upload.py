"""Smoke test for the RAG upload/query endpoints used by the Docs UI.

Run this while the RAG FastAPI server is up (scripts/start_kenzo.command or uvicorn).
"""
import os
import tempfile
import requests

RAG_BASE = os.getenv("RAG_BASE_URL", "http://127.0.0.1:8010")
UPLOAD_EP = f"{RAG_BASE}/rag/upload"
QUERY_EP = f"{RAG_BASE}/rag/query"


def main() -> None:
    payload = "KenzoAI docs upload integration test."
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as tmp:
        tmp.write(payload)
        tmp_path = tmp.name
    try:
        with open(tmp_path, "rb") as fh:
            files = {"file": (os.path.basename(tmp_path), fh.read(), "text/plain")}
            resp = requests.post(UPLOAD_EP, files=files, timeout=90)
        resp.raise_for_status()
        data = resp.json()
        print(f"Upload ok → chunks={data.get('chunks')}, stored={data.get('stored')}")

        query = "What did the integration test mention?"
        resp = requests.get(QUERY_EP, params={"q": query, "k": 3}, timeout=30)
        resp.raise_for_status()
        matches = resp.json().get("matches", [])
        assert matches, "Expected at least one match from the uploaded document"
        print(f"Query ok → {len(matches)} matches")
    finally:
        os.remove(tmp_path)


if __name__ == "__main__":
    main()
