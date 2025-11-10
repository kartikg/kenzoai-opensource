"""Lightweight agent router and tool orchestration."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

import requests

from kenzo_config import get_rag_base_url
from investment_statements import investment_context


@dataclass
class ToolTrace:
    name: str
    title: str
    content: str
    duration_ms: int
    meta: Dict[str, Any]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "content": self.content,
            "duration_ms": self.duration_ms,
            "meta": self.meta,
        }


_RAG_QUERY_ENDPOINT = f"{get_rag_base_url().rstrip('/')}/rag/query"


def _docs_context(prompt: str, k: int = 4, timeout: int = 20) -> ToolTrace:
    start = time.perf_counter()
    meta: Dict[str, Any] = {"k": k}
    try:
        resp = requests.get(_RAG_QUERY_ENDPOINT, params={"q": prompt, "k": k}, timeout=timeout)
        if not resp.ok:
            content = f"Docs search failed: HTTP {resp.status_code}"
            meta["error"] = resp.text
        else:
            matches = resp.json().get("matches", [])
            meta["matches"] = len(matches)
            snippets = []
            for match in matches:
                snippet = (match.get("text") or "").strip()
                if not snippet:
                    continue
                if len(snippet) > 800:
                    snippet = snippet[:800].rstrip() + "..."
                source = ""
                meta_fields = match.get("meta") or {}
                if isinstance(meta_fields, dict):
                    source = meta_fields.get("source", "")
                prefix = f"From {source}:\n" if source else ""
                snippets.append(f"{prefix}{snippet}")
            if snippets:
                content = "\n\n".join(snippets[:k])
            else:
                content = "Docs search returned no relevant passages."
    except Exception as exc:
        content = f"Docs search error: {exc}"
        meta["error"] = str(exc)
    duration_ms = int((time.perf_counter() - start) * 1_000)
    return ToolTrace(
        name="docs_retrieval",
        title="Docs Retrieval",
        content=content,
        duration_ms=duration_ms,
        meta=meta,
    )


def _investment_context(prompt: str, k: int = 4) -> Optional[ToolTrace]:
    start = time.perf_counter()
    ctx = investment_context(prompt, k=k)
    duration_ms = int((time.perf_counter() - start) * 1_000)
    if not ctx:
        return None
    return ToolTrace(
        name="investment_statements",
        title="Statements Context",
        content=ctx,
        duration_ms=duration_ms,
        meta={"k": k},
    )


def gather_tool_traces(agent: str, prompt: str) -> List[ToolTrace]:
    """Return ordered tool traces for the given agent."""
    traces: List[ToolTrace] = []
    if agent == "Docs":
        traces.append(_docs_context(prompt))
    elif agent == "Investment":
        trace = _investment_context(prompt)
        if trace:
            traces.append(trace)
    return traces


def render_tool_block(traces: List[ToolTrace]) -> str:
    if not traces:
        return ""
    blocks = []
    for trace in traces:
        content = trace.content.strip()
        lowered = content.lower()
        if not content or lowered.startswith("docs search"):
            continue
        blocks.append(f"[{trace.title.upper()}]\n{content}")
    return ("\n\n".join(blocks) + "\n") if blocks else ""
