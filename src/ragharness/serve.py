"""FastAPI wrapper: POST /ask returns an answer with citations, or a refusal. Extractive unless LLM_* variables are set."""
from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel, Field

from . import answer as ans
from .chunker import load_corpus
from .retrieval import build

ROOT = Path(__file__).resolve().parents[2]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)


def create_app(corpus: Path | None = None, threshold: float | None = None, retriever: str | None = None, complete=None) -> FastAPI:
    chunks = load_corpus(corpus or ROOT / "corpus")
    ix, retrievers = build(chunks)
    cfg = ROOT / "results" / "eval.json"
    tuned = json.loads(cfg.read_text()) if cfg.exists() else {}
    name = retriever or tuned.get("selected_retriever", "bm25")
    t = threshold if threshold is not None else tuned.get("threshold_tuned_on_dev", ans.DEFAULT_THRESHOLD)
    if complete is None and os.getenv("LLM_BASE_URL") and os.getenv("LLM_MODEL"):
        complete = ans.LLMClient().complete
    answerer = ans.LLMAnswerer(ix, retrievers[name], complete, threshold=t) if complete else ans.ExtractiveAnswerer(ix, retrievers[name], threshold=t)
    app = FastAPI(title="RAG with refusal and verified citations", version="1.0")

    @app.get("/health")
    def health():
        return {"status": "ok", "documents": len({c.doc for c in chunks}), "chunks": len(chunks), "retriever": name, "threshold": t, "mode": "llm" if complete else "extractive"}

    @app.post("/ask")
    def ask(req: AskRequest):
        a = answerer.answer(req.question.strip())
        return {**asdict(a), "citations": [asdict(c) for c in a.citations]}

    return app
