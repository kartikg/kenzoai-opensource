"""Smoke test for the RAG upload/query endpoints used by the Docs UI.

Run this while the RAG FastAPI server is up (scripts/start_kenzo.command or uvicorn).
"""
import os
import tempfile
import time

import requests

RAG_BASE = os.getenv("RAG_BASE_URL", "http://127.0.0.1:8010")
UPLOAD_EP = f"{RAG_BASE}/rag/upload"
QUERY_EP = f"{RAG_BASE}/rag/query"
JOB_EP = f"{RAG_BASE}/rag/jobs"
DOC_EP = f"{RAG_BASE}/rag/documents"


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
        doc_id = data.get("doc_id")
        job_id = data.get("job_id")
        print(f"Queued doc={doc_id} job={job_id}")

        status = None
        for _ in range(60):
            job_resp = requests.get(f"{JOB_EP}/{job_id}", timeout=30)
            job_resp.raise_for_status()
            job = job_resp.json().get("job", {})
            status = job.get("status")
            if status in {"completed", "error"}:
                if status == "error":
                    raise RuntimeError(f"Ingestion error: {job.get('error')}")
                break
            time.sleep(0.5)
        else:
            raise TimeoutError("Job did not complete in time")

        query = "What did the integration test mention?"
        resp = requests.get(QUERY_EP, params={"q": query, "k": 3}, timeout=30)
        resp.raise_for_status()
        matches = resp.json().get("matches", [])
        assert matches, "Expected at least one match from the uploaded document"
        print(f"Query ok → {len(matches)} matches")
        if doc_id:
            requests.delete(f"{DOC_EP}/{doc_id}", timeout=30)
    finally:
        os.remove(tmp_path)


if __name__ == "__main__":
    main()
