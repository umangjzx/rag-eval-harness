# RAG with refusal, verified citations and an evaluation harness

Question answering over 25 project READMEs (about 0.4 MB, 713 chunks), built so that **every claim about its quality is measured** by code in this repo, on questions it was not tuned on.

Three ideas:

1. **No answer without a checkable source.** Every answer carries a citation whose quote must appear *verbatim* in the cited chunk. A model answer whose quote cannot be found is replaced by a refusal.
2. **Refusing is a feature.** If the question's terms are not covered by what was retrieved, the system says so instead of guessing.
3. **Measure it.** 70 hand-written questions (50 answerable, 20 deliberately unanswerable), split into dev and test. The refusal threshold is tuned on dev; headline numbers are test, with 95% confidence intervals.

No model download and no API key is needed to run or evaluate it. The retrievers are BM25, TF-IDF and their fusion, written from scratch. `build()` also wraps each of the three in a `DocAware` variant (`bm25+doc`, `tfidf+doc`, `hybrid+doc`) that ranks a document's chunks first when the question names that document, so six retrievers are built in total. An optional LLM path (any OpenAI-compatible endpoint: Groq, Gemini, OpenRouter, Ollama) uses the same verification, **but I have only tested it against a stub, never a live model**.

## Results (`python -m ragharness.evaluate`, saved in `results/eval.json`)

**Retrieval**: did a top-k chunk from the right document literally contain the answer? (all 50 answerable questions)

| Retriever | hit@1 | hit@3 | hit@5 | MRR |
|---|---|---|---|---|
| BM25 | **0.58** | **0.76** | 0.82 | **0.686** |
| BM25 + document-name boost | 0.54 | 0.74 | 0.82 | 0.658 |
| Hybrid (BM25 + TF-IDF, RRF) | 0.38 | 0.70 | 0.80 | 0.570 |
| TF-IDF cosine | 0.32 | 0.56 | 0.74 | 0.483 |

hit@5 for BM25 is 0.82 (95% CI about 0.69 to 0.90). Plain BM25 beat the fancier variants, and the 0.03 gap to the document-name boost is within noise on 50 questions.

**Answers** (extractive answerer, test split: 25 answerable + 10 unanswerable; threshold 0.55 tuned on dev):

| Metric | With refusal | Never refuse |
|---|---|---|
| Correct answer text (answerable) | 32% (CI 17 to 52%) | 44% |
| Citation quote is verbatim in its chunk | **100%** of answered | 100% |
| Wrongly refused (answerable) | 24% | 0% |
| Correctly refused (unanswerable) | **60%** (CI 31 to 83%) | 0% |
| Answered anyway, i.e. hallucinated | 40% | **100%** |

Read this plainly:

- Refusal works, but not perfectly: it cuts "answers anyway" on unanswerable questions from 100% to 40%, and costs some correct answers.
- **The threshold overfit dev.** On the 10 dev unanswerables it refused all of them (100%); on test it refused 60%. That is exactly what a 10-question tuning set does, and it is why the test split exists.
- The extractive answerer is weak: even with the right chunk in the top 5 (82%), choosing the right sentence gets 44% (and only 32% once refusals are counted). That gap is what an LLM reader would be for, and I did not measure that.
- Citation validity is 100% because the extractive quote is sliced straight from the chunk. The check matters for the LLM path, where it is tested with stubs (fabricated quote, unknown chunk id, malformed JSON, network failure, injected refusal) and always ends in a refusal.

## Architecture

```mermaid
flowchart LR
    corpus[("corpus/*.md<br/>project READMEs")]
    chunker["chunker.py<br/>load_corpus, chunk_markdown"]
    index["retrieval.py Index<br/>tokens, TF, IDF"]
    subgraph retr["retrievers built by build()"]
        bm25["BM25"]
        tfidf["TfIdf"]
        hybrid["Hybrid (rank fusion)"]
        docaware["DocAware variants<br/>bm25+doc, tfidf+doc, hybrid+doc"]
    end
    cov["coverage()<br/>refusal threshold check"]
    ext["ExtractiveAnswerer<br/>best sentence, verbatim quote"]
    llm["LLMAnswerer<br/>optional, LLM_BASE_URL set"]
    endpoint["OpenAI-compatible endpoint"]
    verify["verify_citations()<br/>quote must be verbatim in chunk"]
    result["Answer with citation<br/>or refusal"]
    api["serve.py<br/>FastAPI: POST /ask, GET /health"]
    questions[("eval/questions.jsonl<br/>dev and test split")]
    evalpy["evaluate.py<br/>retrieval metrics, tune threshold on dev,<br/>grade on test"]
    results[("results/eval.json")]
    corpus --> chunker
    chunker --> index
    index --> bm25
    index --> tfidf
    index --> hybrid
    bm25 --> docaware
    tfidf --> docaware
    hybrid --> docaware
    retr --> cov
    cov -->|"below threshold"| result
    cov -->|"covered"| ext
    cov -->|"covered"| llm
    llm -->|"chat completion"| endpoint
    llm --> verify
    ext --> result
    verify --> result
    api --> ext
    api -.-> llm
    questions --> evalpy
    evalpy --> retr
    evalpy --> ext
    evalpy --> results
    results -.->|"selected retriever and threshold"| api
```

- **Chunking and index:** `src/ragharness/chunker.py` (`load_corpus`) and `src/ragharness/retrieval.py` (`Index`, `BM25`, `TfIdf`, `Hybrid`, `DocAware`, `build`).
- **Answering, refusal and citation check:** `src/ragharness/answer.py` (`ExtractiveAnswerer`, `LLMAnswerer`, `verify_citations`); `coverage()` in `retrieval.py` drives the refusal threshold.
- **API:** `src/ragharness/serve.py` (`create_app`), which reads the selected retriever and tuned threshold from `results/eval.json`.
- **Evaluation:** `src/ragharness/evaluate.py` with `eval/questions.jsonl` (built by `tools/build_questions.py`), writing `results/eval.json`, which CI recomputes and compares.

## What I did, in order (so you can judge the numbers)

1. Built the question set; every gold string is checked to literally occur in its document, and every unanswerable question is checked to have no matching term anywhere in the corpus (`tools/build_questions.py`).
2. First full run, **including test** (BM25 hit@5 0.84, answer correct 0.32, correct refusal 0.60).
3. Read only the dev failures (wrong project retrieved, wrong sentence picked). Added a document-name boost and a preference for sentences with digits for "how many / which port" questions. The boost helped dev slightly (MRR 0.619 to 0.653) and **hurt test** (0.744 to 0.649): it did not generalise. Because the selection rule is "best dev MRR", the shipped default is the boosted BM25 even though plain BM25 is better overall. I left the rule alone rather than choose after seeing test.
4. A unit test then exposed a real bug: chunks shorter than 40 characters were dropped, losing one-line facts such as "19 tests". Lowering the minimum to 15 changed the numbers by about two points.

## Corpus

READMEs of my own projects, copied into `corpus/`. Five files that contain demo account credentials or a student's name and registration number were left out, and the rest were scanned for keys and passwords. Questions are written about facts in those files, so this measures retrieval and refusal on technical documentation, not general knowledge.

## Run

```bash
pip install -r requirements-dev.txt
export PYTHONPATH=src                            # PowerShell: $env:PYTHONPATH="src"
python -m ragharness.evaluate                    # rewrites results/eval.json
python -m pytest                                 # 33 tests, about 4 seconds
uvicorn ragharness.serve:create_app --factory    # POST /ask {"question": "..."}
```

Optional LLM mode (untested live): set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`.

## Limits

- 70 questions written by one person who also built the system: small, and not independent. Confidence intervals are wide.
- Answers are scored by whether a gold string appears in the answer text. A correct paraphrase would count as wrong.
- Lexical retrieval only. Questions that paraphrase the document will miss; no dense retriever was evaluated.
- One corpus, one style (README prose, tables, code). Results will not transfer to other document types.
- The API has no authentication or rate limit.
