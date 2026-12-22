# Bias Detection in Text using NLP

Classifies text as biased or unbiased, explains why, and (new) proposes a **verified** neutral rewrite.

## Two ways to run it

**1. Streamlit app (original, `main.py`)**
```bash
pip install -r requirements.txt
streamlit run main.py
```

**2. v2 API (`bias/`, lightweight: no NLTK downloads, no Streamlit)**
```bash
pip install -r requirements-api.txt
python -m bias.train          # honest evaluation, trains and saves the model
python -m bias.api            # http://127.0.0.1:8000/docs
curl -X POST localhost:8000/analyze -H "Content-Type: application/json" -d '{"text": "Women are naturally better at nursing than men."}'
curl -X POST localhost:8000/rewrite -H "Content-Type: application/json" -d '{"text": "Those immigrants are lazy."}'
```

- `POST /analyze`: label, probability, confidence, **rule findings with the quoted phrase** (universal generalisation, innate-trait claim, stereotype, distrust/exclusion, scapegoating, loaded question) and the words *in your text* that drove the score (the old app showed global top coefficients regardless of the input).
- `POST /rewrite`: with an LLM (`LLM_PROVIDER` = `ollama`, `groq`, `gemini` or `openrouter`; see `.env.example`) an agent proposes a neutral rewrite and checks it with the detector, revising until it passes. The result is **re-scored in code**, so `verified` is honest. Without an LLM you get findings and rule-based guidance.
- The saved model is integrity-checked (`.sha256` sidecar) before loading, because loading a tampered pickle can execute code.

## Read this before trusting the numbers

The provided datasets are much smaller than their names suggest:

| File | Rows | Unique texts |
|---|---|---|
| `bias_dataset.csv` | 116 | 116 (hand-written) |
| `bias_detection_dataset_2000.csv` | 2,000 | 177 (template-generated) |
| `bias_detection_dataset_50000.csv` | 50,000 | 180 |

Splitting duplicated rows into train and test leaks test data into training, which is why the original app reports near-perfect scores. `python -m bias.train` de-duplicates and reports: 5-fold CV on unique texts ~0.94 accuracy (still optimistic because templates repeat), **train on synthetic, test on hand-written: ~0.62 accuracy**, train on hand-written, test on synthetic: ~0.99. Treat this as a demo-quality classifier: with this little data it picks up spurious cues, so the rule lexicon is a deliberate safety net (it can only raise the flag). Real use needs a larger, human-labelled, diverse corpus and a human in the loop.

## Tests
```bash
pip install -r requirements-dev.txt && python -m pytest      # 12 tests, no network
docker build -t bias-api . && docker run -p 8000:8000 bias-api
```
