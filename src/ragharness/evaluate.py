"""The evaluation harness. Every number in the README comes from here.

Protocol: the refusal threshold is tuned on the DEV questions only; all headline numbers are reported on TEST.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from . import answer as ans
from .chunker import Chunk, load_corpus
from .retrieval import build
from .text import squash

ROOT = Path(__file__).resolve().parents[2]
KS = (1, 3, 5)


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion. Test sets this small need one."""
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3))


def load_questions(path: Path | None = None) -> list[dict]:
    path = path or ROOT / "eval" / "questions.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def bears_answer(chunk: Chunk, q: dict) -> bool:
    """An answer-bearing chunk is from the gold document and literally contains an acceptable gold string."""
    if chunk.doc != q["gold_doc"]:
        return False
    body = squash(chunk.text).lower()
    return any(squash(g).lower() in body for g in q["gold"])


def retrieval_metrics(retriever, chunks: list[Chunk], questions: list[dict], depth: int = 10) -> dict:
    qs = [q for q in questions if q["answerable"]]
    hits = {k: 0 for k in KS}
    rr = 0.0
    for q in qs:
        ranked = [chunks[i] for i, _ in retriever.search(q["question"], depth)]
        first = next((r for r, c in enumerate(ranked, 1) if bears_answer(c, q)), None)
        if first:
            rr += 1 / first
            for k in KS:
                hits[k] += first <= k
    n = len(qs)
    return {"n": n, **{f"hit@{k}": round(hits[k] / n, 3) for k in KS}, "mrr": round(rr / n, 3), **{f"hit@{k}_ci95": wilson(hits[k], n) for k in KS}}


def grade(answerer, chunks_by_id: dict[str, Chunk], questions: list[dict]) -> dict:
    """Answer quality. For answerable questions: correct text, valid and supporting citation, false refusals.
    For unanswerable ones: how often it correctly refuses."""
    a_n = u_n = correct = supported = valid = false_refusal = right_refusal = 0
    for q in questions:
        r = answerer.answer(q["question"])
        if q["answerable"]:
            a_n += 1
            false_refusal += r.refused
            if r.refused:
                continue
            body = squash(r.text).lower()
            correct += any(squash(g).lower() in body for g in q["gold"])
            retrieved = {cid: chunks_by_id[cid] for cid in r.retrieved}
            valid += ans.verify_citations(r.citations, retrieved) is None
            supported += any(bears_answer(chunks_by_id[c.chunk_id], q) for c in r.citations if c.chunk_id in chunks_by_id)
        else:
            u_n += 1
            right_refusal += r.refused
    return {
        "answerable": a_n, "unanswerable": u_n,
        "answer_correct": round(correct / a_n, 3), "answer_correct_ci95": wilson(correct, a_n),
        "citation_valid_of_answered": round(valid / max(1, a_n - false_refusal), 3),
        "citation_supports_answer": round(supported / a_n, 3),
        "false_refusal_rate": round(false_refusal / a_n, 3), "false_refusal_ci95": wilson(false_refusal, a_n),
        "correct_refusal_rate": round(right_refusal / u_n, 3), "correct_refusal_ci95": wilson(right_refusal, u_n),
        "hallucinated_answer_rate": round(1 - right_refusal / u_n, 3),
    }


def tune_threshold(make_answerer, chunks_by_id, dev: list[dict], grid=None) -> tuple[float, list[dict]]:
    """Pick the threshold that maximises (answerable correct + correct refusals) / 2 on DEV. Ties go to the lower one."""
    grid = grid or [round(x, 2) for x in [i / 20 for i in range(21)]]
    rows = []
    for t in grid:
        g = grade(make_answerer(t), chunks_by_id, dev)
        rows.append({"threshold": t, "score": round((g["answer_correct"] + g["correct_refusal_rate"]) / 2, 4), "answer_correct": g["answer_correct"], "correct_refusal_rate": g["correct_refusal_rate"]})
    best = max(rows, key=lambda r: (r["score"], -r["threshold"]))
    return best["threshold"], rows


def run(corpus: Path | None = None, questions_path: Path | None = None) -> dict:
    chunks = load_corpus(corpus or ROOT / "corpus")
    ix, retrievers = build(chunks)
    by_id = {c.id: c for c in chunks}
    qs = load_questions(questions_path)
    dev = [q for q in qs if q["split"] == "dev"]
    test = [q for q in qs if q["split"] == "test"]

    retrieval = {name: {"dev": retrieval_metrics(r, chunks, dev), "test": retrieval_metrics(r, chunks, test), "all": retrieval_metrics(r, chunks, qs)} for name, r in retrievers.items()}
    best_name = max(retrievers, key=lambda n: (retrieval[n]["dev"]["mrr"], n == "hybrid"))  # chosen on DEV only
    retriever = retrievers[best_name]

    def make(t: float):
        return ans.ExtractiveAnswerer(ix, retriever, threshold=t)

    threshold, grid = tune_threshold(make, by_id, dev)
    return {
        "corpus": {"documents": len({c.doc for c in chunks}), "chunks": len(chunks)},
        "questions": {"dev": len(dev), "test": len(test), "answerable": sum(q["answerable"] for q in qs), "unanswerable": sum(not q["answerable"] for q in qs)},
        "retrieval": retrieval,
        "selected_retriever": best_name,
        "threshold_tuned_on_dev": threshold,
        "threshold_grid_dev": grid,
        "answers_test": grade(make(threshold), by_id, test),
        "answers_test_no_refusal_baseline": grade(make(0.0), by_id, test),
        "answers_dev": grade(make(threshold), by_id, dev),
    }


if __name__ == "__main__":
    res = run()
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "eval.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "threshold_grid_dev"}, indent=2))
