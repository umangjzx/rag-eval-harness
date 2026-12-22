import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ragharness import answer as ans
from ragharness import evaluate as ev
from ragharness.chunker import Chunk, chunk_markdown, load_corpus
from ragharness.retrieval import BM25, DocAware, Hybrid, Index, TfIdf, coverage, doc_aliases
from ragharness.serve import create_app
from ragharness.text import squash, stem, tokenize

ROOT = Path(__file__).resolve().parents[1]

DOC_A = """# Alpha Service

![badge](x.png)

Alpha listens on port 9001 and stores events in PostgreSQL.

## Testing

Run `pytest`: 42 tests pass.

```mermaid
graph TD; A-->B
```
"""
DOC_B = "# Beta Tool\n\nBeta is a command line tool that formats Markdown tables and uses a Redis cache for speed.\n"


@pytest.fixture(scope="module")
def tiny():
    chunks = chunk_markdown("alpha.md", DOC_A) + chunk_markdown("beta.md", DOC_B)
    ix = Index(chunks)
    return chunks, ix


# ---------- text ----------
def test_tokenize_stopwords_numbers_and_plurals():
    assert tokenize("The tests are 37.2 percent, and ports!") == ["test", "37.2", "percent", "port"]
    assert tokenize("The and of") == []
    assert stem("class") == "class" and stem("queries") == "query" and stem("status") == "status"
    assert squash("a \n  b\t c") == "a b c"


# ---------- chunker ----------
def test_chunker_strips_noise_keeps_headings_and_drops_mermaid():
    cs = chunk_markdown("alpha.md", DOC_A)
    text = " ".join(c.text for c in cs)
    assert "badge" not in text and "graph TD" not in text
    assert any(c.heading == "Alpha Service > Testing" and "42 tests" in c.text for c in cs)
    assert all(c.id.startswith("alpha.md#") for c in cs)


def test_chunker_respects_max_size_and_handles_empty_and_huge_lines():
    assert chunk_markdown("e.md", "") == []
    assert chunk_markdown("e.md", "# only a heading") == []
    big = "# T\n\n" + "word " * 2000
    cs = chunk_markdown("big.md", big)
    assert len(cs) > 1 and all(len(c.text) <= 900 for c in cs)
    table = "# T\n\n" + "\n".join(f"| row {i} | value value value value |" for i in range(200))
    assert all(len(c.text) <= 900 for c in chunk_markdown("t.md", table))


def test_chunks_never_cross_sections():
    md = "# A\n\n" + "alpha text goes here " * 3 + "\n\n# B\n\n" + "beta text goes here " * 3
    cs = chunk_markdown("x.md", md)
    assert {c.heading for c in cs} == {"A", "B"}


def test_corpus_loads_and_ids_are_unique():
    cs = load_corpus(ROOT / "corpus")
    assert len({c.id for c in cs}) == len(cs) > 300


# ---------- retrieval ----------
def test_bm25_and_tfidf_rank_the_right_chunk_first(tiny):
    chunks, ix = tiny
    for r in (BM25(ix), TfIdf(ix), Hybrid(ix)):
        top = chunks[r.search("which port does alpha listen on", 1)[0][0]]
        assert top.doc == "alpha.md" and "9001" in top.text
        top = chunks[r.search("redis cache", 1)[0][0]]
        assert top.doc == "beta.md"


def test_retrievers_return_nothing_for_unknown_terms_and_empty_queries(tiny):
    _, ix = tiny
    for r in (BM25(ix), TfIdf(ix), Hybrid(ix)):
        assert r.search("zzzqqq", 5) == []
        assert r.search("", 5) == []
        assert r.search("the and of", 5) == []


def test_empty_corpus_is_rejected():
    with pytest.raises(ValueError):
        Index([])


def test_doc_aware_prefers_the_named_document(tiny):
    chunks, ix = tiny
    assert "alpha" in doc_aliases(chunks)["alpha.md"]
    r = DocAware(BM25(ix), ix)
    assert chunks[r.search("what does beta use", 1)[0][0]].doc == "beta.md"


def test_coverage_is_high_for_supported_and_low_for_unknown_questions(tiny):
    chunks, ix = tiny
    i = next(i for i, c in enumerate(chunks) if "9001" in c.text)
    assert coverage(ix, "alpha port 9001", i) > 0.9
    assert coverage(ix, "alpha terraform kubernetes", i) < 0.5
    assert coverage(ix, "", i) == 0.0


# ---------- extractive answers ----------
def test_extractive_answer_is_a_verbatim_cited_quote(tiny):
    chunks, ix = tiny
    a = ans.ExtractiveAnswerer(ix, BM25(ix), threshold=0.5).answer("Which port does Alpha listen on?")
    assert not a.refused and "9001" in a.text
    assert ans.verify_citations(a.citations, {c.id: c for c in chunks}) is None


def test_extractive_refuses_unknown_topics_and_empty_questions(tiny):
    _, ix = tiny
    answerer = ans.ExtractiveAnswerer(ix, BM25(ix), threshold=0.5)
    for q in ["What is the Kubernetes cluster size of Alpha?", "???", "", "the and of"]:
        r = answerer.answer(q)
        assert r.refused and r.text == ans.REFUSAL and not r.citations


# ---------- verification and the LLM path (stubbed: no live model was called) ----------
def test_verify_citations_rejects_fabrications(tiny):
    chunks, _ = tiny
    by_id = {c.id: c for c in chunks}
    cid = next(c.id for c in chunks if "9001" in c.text)
    assert ans.verify_citations([ans.Citation(cid, "Alpha listens on port   9001")], by_id) is None  # whitespace-insensitive
    assert "not verbatim" in ans.verify_citations([ans.Citation(cid, "Alpha listens on port 9999")], by_id)
    assert "not retrieved" in ans.verify_citations([ans.Citation("nope#1", "x")], by_id)
    assert ans.verify_citations([], by_id) == "no citations"
    assert "not verbatim" in ans.verify_citations([ans.Citation(cid, "   ")], by_id)


def llm(tiny, reply):
    _, ix = tiny
    return ans.LLMAnswerer(ix, BM25(ix), lambda s, u: reply if isinstance(reply, str) else reply(s, u), threshold=0.5)


def cid_of(tiny):
    return next(c.id for c in tiny[0] if "9001" in c.text)


def test_llm_answer_with_valid_citation_is_accepted(tiny):
    reply = json.dumps({"answer": "Port 9001.", "citations": [{"id": cid_of(tiny), "quote": "Alpha listens on port 9001"}]})
    a = llm(tiny, reply).answer("Which port does Alpha listen on?")
    assert not a.refused and a.text == "Port 9001."


@pytest.mark.parametrize("reply,why", [
    ('{"answer": "Port 1.", "citations": [{"id": "CID", "quote": "Alpha listens on port 1"}]}', "not verbatim"),
    ('{"answer": "Port 1.", "citations": [{"id": "ghost#9", "quote": "x"}]}', "not retrieved"),
    ('{"answer": "Port 9001.", "citations": []}', "no citations"),
    ('{"answer": "Port 9001."}', "no citations"),
    ('{"answer": "", "citations": [{"id": "CID", "quote": "Alpha listens on port 9001"}]}', "empty answer"),
    ('{"answer": "x", "citations": [{"quote": "q"}]}', "malformed"),
    ('{"refuse": true}', "refused"),
    ("I think it is 9001", "unusable"),
    ("{not json}", "unusable"),
])
def test_llm_answer_is_refused_when_the_model_output_cannot_be_verified(tiny, reply, why):
    a = llm(tiny, reply.replace("CID", cid_of(tiny))).answer("Which port does Alpha listen on?")
    assert a.refused and why in a.note


def test_llm_network_failure_and_low_coverage_never_crash_or_call_the_model(tiny):
    def boom(s, u):
        raise OSError("network down")

    assert "unusable" in llm(tiny, boom).answer("Which port does Alpha listen on?").note
    calls = []
    a = llm(tiny, lambda s, u: calls.append(1) or "{}").answer("What is the Kubernetes cluster size?")
    assert a.refused and not calls


def test_llm_client_requires_configuration(monkeypatch):
    for v in ("LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(v, raising=False)
    with pytest.raises(ValueError):
        ans.LLMClient()


def test_prompt_marks_passages_as_untrusted(tiny):
    seen = {}

    def spy(system, user):
        seen["s"], seen["u"] = system, user
        return '{"refuse": true}'

    llm(tiny, spy).answer("Which port does Alpha listen on?")
    assert "untrusted" in seen["s"] and "[alpha.md#" in seen["u"]


# ---------- evaluation harness ----------
def test_wilson_interval_properties():
    lo, hi = ev.wilson(5, 10)
    assert lo < 0.5 < hi and 0 <= lo and hi <= 1
    assert ev.wilson(0, 0) == (0.0, 1.0)
    assert ev.wilson(10, 10)[1] == 1.0 and ev.wilson(0, 10)[0] == 0.0
    assert ev.wilson(50, 100)[1] - ev.wilson(50, 100)[0] < ev.wilson(5, 10)[1] - ev.wilson(5, 10)[0]


def test_bears_answer_requires_the_gold_document_and_string():
    c = Chunk("a.md#0", "a.md", "h", "Port   9001 here")
    q = {"gold_doc": "a.md", "gold": ["port 9001"]}
    assert ev.bears_answer(c, q)
    assert not ev.bears_answer(c, {"gold_doc": "b.md", "gold": ["port 9001"]})
    assert not ev.bears_answer(c, {"gold_doc": "a.md", "gold": ["port 1"]})


def test_retrieval_metrics_on_a_known_ranking(tiny):
    chunks, ix = tiny
    qs = [
        {"question": "which port does alpha listen on", "answerable": True, "gold_doc": "alpha.md", "gold": ["9001"]},
        {"question": "redis cache", "answerable": True, "gold_doc": "beta.md", "gold": ["Redis"]},
        {"question": "nothing here", "answerable": False, "gold_doc": None, "gold": []},
    ]
    m = ev.retrieval_metrics(BM25(ix), chunks, qs)
    assert m["n"] == 2 and m["hit@1"] == 1.0 and m["mrr"] == 1.0


def test_grade_counts_refusals_and_correctness(tiny):
    chunks, ix = tiny
    by_id = {c.id: c for c in chunks}
    qs = [
        {"question": "Which port does Alpha listen on?", "answerable": True, "gold_doc": "alpha.md", "gold": ["9001"]},
        {"question": "What is the Kubernetes cluster size?", "answerable": False, "gold_doc": None, "gold": []},
    ]
    g = ev.grade(ans.ExtractiveAnswerer(ix, BM25(ix), threshold=0.5), by_id, qs)
    assert g["answer_correct"] == 1.0 and g["correct_refusal_rate"] == 1.0 and g["false_refusal_rate"] == 0.0
    g0 = ev.grade(ans.ExtractiveAnswerer(ix, BM25(ix), threshold=0.0), by_id, qs)
    assert g0["hallucinated_answer_rate"] in (0.0, 1.0)


def test_question_set_is_valid_balanced_and_checked_against_the_corpus():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "build_questions.py")], capture_output=True, text=True, cwd=ROOT, check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    qs = ev.load_questions()
    assert len({q["id"] for q in qs}) == len(qs)
    for split in ("dev", "test"):
        part = [q for q in qs if q["split"] == split]
        assert sum(q["answerable"] for q in part) >= 20 and sum(not q["answerable"] for q in part) >= 8
    assert not any(q["answerable"] and not q["gold"] for q in qs)


def test_the_full_evaluation_runs_and_is_internally_consistent():
    res = ev.run()
    assert res["questions"]["dev"] + res["questions"]["test"] == 70
    assert res["selected_retriever"] in res["retrieval"]
    # the threshold was chosen on dev: it must be the dev optimum
    best = max(res["threshold_grid_dev"], key=lambda r: (r["score"], -r["threshold"]))
    assert best["threshold"] == res["threshold_tuned_on_dev"]
    # with no refusal threshold nothing is refused and every unanswerable question gets an answer
    base = res["answers_test_no_refusal_baseline"]
    assert base["false_refusal_rate"] == 0.0 and base["hallucinated_answer_rate"] == 1.0
    assert res["answers_test"]["citation_valid_of_answered"] == 1.0


# ---------- API ----------
def test_api_answers_refuses_and_validates():
    api = TestClient(create_app())
    h = api.get("/health").json()
    assert h["status"] == "ok" and h["mode"] == "extractive" and h["documents"] == 25
    ok = api.post("/ask", json={"question": "How many tests does PhishGuard have?"}).json()
    assert not ok["refused"] and ok["citations"] and ok["citations"][0]["chunk_id"] in ok["retrieved"]
    no = api.post("/ask", json={"question": "Which projects use Terraform for infrastructure?"}).json()
    assert no["refused"] and no["citations"] == []
    assert api.post("/ask", json={"question": ""}).status_code == 422
    assert api.post("/ask", json={"question": "x" * 501}).status_code == 422
    assert api.post("/ask", json={}).status_code == 422
