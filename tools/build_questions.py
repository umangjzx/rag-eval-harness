"""Builds eval/questions.jsonl and checks it against the corpus.

Answerable: (doc, question, [acceptable gold strings]); every gold string must literally occur in that doc.
Unanswerable: (question, [terms that must NOT occur anywhere in the corpus]) so "not in the documents" is verifiable.
dev/test are assigned by alternating, per kind, so both splits get a similar mix.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"

ANSWERABLE = [
    ("sentinel-soc", "Does Sentinel need an API key to run end to end?", ["no API key"]),
    ("sentinel-soc", "What kind of SQL does Sentinel allow?", ["Single read-only"]),
    ("supply-chain-copilot", "Which LLM does the supply chain copilot demo use on Databricks?", ["Llama 3.3 70B"]),
    ("supply-chain-copilot", "How many tests run in CI for the supply chain copilot?", ["39 tests"]),
    ("supply-chain-copilot", "Which Node version do CI and the Docker image use for the copilot?", ["Node 22"]),
    ("supply-chain-copilot", "What engine runs the text-to-SQL locally?", ["DuckDB"]),
    ("vayucast", "What mean absolute error did VayuCast achieve in the backtest?", ["37.2"]),
    ("vayucast", "How many stations are in the NCR station registry?", ["65-station"]),
    ("vayucast", "Which gradient boosting library powers the VayuCast emulator?", ["LightGBM"]),
    ("vayucast", "Which Smart India Hackathon problem statement is VayuCast for?", ["26082"]),
    ("real-time-sign-language-translator", "Which library finds the hand landmarks in the sign language translator?", ["MediaPipe"]),
    ("real-time-sign-language-translator", "What local address does the sign language app run on?", ["127.0.0.1:5000"]),
    ("Procrastination-Early-Warning-System-PEWS-", "Which port does the PEWS backend listen on?", ["--port 8000"]),
    ("Procrastination-Early-Warning-System-PEWS-", "What did the original PEWS model always predict?", ["always focused"]),
    ("Procrastination-Early-Warning-System-PEWS-", "Which database stores behavioural data in PEWS?", ["SQLite"]),
    ("PhishGuardAI-Link-Analyzer", "How many tests does PhishGuard have?", ["23 tests"]),
    ("PhishGuardAI-Link-Analyzer", "Which free feed does PhishGuard use for reputation without a key?", ["OpenPhish"]),
    ("Video-Summarizer-Youtube", "Which port does the YouTube MCP server use on my computer?", ["port 8080"]),
    ("Video-Summarizer-Youtube", "What tunnel tool exposes the YouTube MCP server?", ["ngrok"]),
    ("mlops-model-lifecycle", "What accuracy did the v1 model get on the shifted traffic?", ["0.579"]),
    ("mlops-model-lifecycle", "How many tests does the model lifecycle project have?", ["19 tests"]),
    ("mlops-model-lifecycle", "Which algorithm became version 2 after the retrain?", ["gradient boosting"]),
    ("Dsa_Visualizer", "How many tests does the DSA visualizer run?", ["430"]),
    ("civicpulse", "Which database does CivicPulse use?", ["SQLite"]),
    ("civicpulse", "Which licence is CivicPulse released under?", ["MIT License"]),
    ("Agrilens", "How many server tests does AgriLens have?", ["18 tests"]),
    ("Agrilens", "Which runtime executes the plant disease CNN in AgriLens?", ["ONNX Runtime"]),
    ("Agrilens", "Which database does the AgriLens server connect to?", ["mongodb"]),
    ("GoalWise", "Which local server powers the Describe your situation helper in GoalWise?", ["Ollama"]),
    ("GoalWise", "How large is the GoalWise API Docker image?", ["974 MB"]),
    ("amazon-ads-search-term-analytics", "How many tests are in the Amazon Ads analytics project?", ["15 tests"]),
    ("amazon-ads-search-term-analytics", "Which command line flag sets the target ACOS?", ["--target-acos"]),
    ("Driver_drowsiness_prediction", "How many labelled images does the drowsiness dataset have?", ["66,521"]),
    ("Driver_drowsiness_prediction", "Which architecture combines MobileNetV3 with temporal modelling?", ["BiLSTM"]),
    ("Driver_drowsiness_prediction", "What is the fallback chain for face detection in the drowsiness system?", ["Haar Cascades"]),
    ("Hybrid-ML-Pipeline-for-Solar-Irradiance-Prediction", "Which UI framework does the solar irradiance app use?", ["Streamlit"]),
    ("Lending-Club-Loan-Prediction", "Which technique handles class imbalance in the loan prediction project?", ["SMOTE"]),
    ("Cognisync-Neurorehabilitation", "Which browser API does Cognisync rely on for audio?", ["Web Audio API"]),
    ("Stock-Prediction-Dashboard-AI", "Which test method evaluates the stock models?", ["walk-forward"]),
    ("Indian-Crime-Data-Analytics-ML-Platform", "How many tests does the Indian crime analytics project have?", ["11 tests"]),
    ("Disease-Prediction-and-Recommendation-System", "Which framework replaced Flask in the disease prediction API?", ["FastAPI"]),
    ("Cyber-Threat-Intelligence-using-NLP", "Which transformer model does the threat intelligence project use for entity extraction?", ["bert-large-cased-finetuned-conll03"]),
    ("Cyber-Threat-Intelligence-using-NLP", "How many tests does the cyber threat intelligence project have?", ["13 tests"]),
    ("Bias-detection-in-text-Using-NLP", "How many rows does bias_dataset.csv really contain?", ["116"]),
    ("india-traffic-accident-analytics", "What accuracy does always predicting Slight give on the traffic data?", ["84.6%"]),
    ("india-traffic-accident-analytics", "How many rows does the traffic accident dataset have?", ["12,316"]),
    ("stockmarket-intelligence", "Which framework is the stock market intelligence frontend built with?", ["Next.js 16"]),
    ("stockmarket-intelligence", "Which port does the stock market intelligence API container use?", ["8000"]),
    ("sentinel-soc", "What does Sentinel run when no LLM key is set?", ["deterministic offline analyst"]),
    ("supply-chain-copilot", "Is the supply chain copilot demo public and rate limited?", ["rate-limited"]),
]

# (question, terms that must be absent from the whole corpus)
UNANSWERABLE = [
    ("What is the monthly salary of the author?", ["salary"]),
    ("How many GitHub stars does Sentinel have?", ["stars"]),
    ("Which projects use the Rust programming language?", ["rust"]),
    ("What GPU was used to train the PEWS LSTM?", ["rtx", "a100", "v100"]),
    ("What are the support helpdesk opening hours?", ["opening hours"]),
    ("Which projects were deployed on Kubernetes?", ["kubernetes", "k8s"]),
    ("How much venture capital did Sentinel raise?", ["venture"]),
    ("Which project uses the Mistral Large model?", ["mistral large"]),
    ("How many users does AgriLens have in production?", ["monthly active", "daily active"]),
    ("What is the exchange rate used by the stock dashboard for yen?", ["yen"]),
    ("Which projects use Terraform for infrastructure?", ["terraform"]),
    ("What is the uptime SLA of the supply chain demo?", ["uptime sla"]),
    ("Which university did the author graduate from?", ["graduated", "university of"]),
    ("What is the latency of the GraphQL endpoint in VayuCast?", ["graphql"]),
    ("Which project uses Redis as a message broker?", ["rabbitmq", "kafka"]),
    ("How much did the Databricks workspace cost per month?", ["per month cost", "monthly cost"]),
    ("What is the cat breed classification accuracy?", ["cat breed"]),
    ("Which projects are written in Go?", ["golang"]),
    ("What is the CEO of Coal India's name?", ["chairman and managing director"]),
    ("What is the battery life of the drowsiness detection camera?", ["battery life"]),
]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).lower()


def build() -> list[dict]:
    rows = []
    for i, (doc, q, gold) in enumerate(ANSWERABLE):
        rows.append({"id": f"a{i:02d}", "question": q, "answerable": True, "gold_doc": doc + ".md", "gold": gold, "split": "dev" if i % 2 == 0 else "test"})
    for i, (q, _absent) in enumerate(UNANSWERABLE):
        rows.append({"id": f"u{i:02d}", "question": q, "answerable": False, "gold_doc": None, "gold": [], "split": "dev" if i % 2 == 0 else "test"})
    return rows


def check() -> list[str]:
    problems = []
    texts = {p.name: norm(p.read_text(encoding="utf-8")) for p in CORPUS.glob("*.md")}
    whole = " ".join(texts.values())
    for doc, q, gold in ANSWERABLE:
        t = texts.get(doc + ".md")
        if t is None:
            problems.append(f"missing doc {doc}")
        elif not any(norm(g) in t for g in gold):
            problems.append(f"gold not in {doc}: {gold}")
    for q, absent in UNANSWERABLE:
        for term in absent:
            if re.search(r"\b" + re.escape(norm(term)) + r"\b", whole):
                problems.append(f"unanswerable question has its term in the corpus: {q!r} -> {term!r}")
    return problems


if __name__ == "__main__":
    issues = check()
    if issues:
        print("\n".join(issues))
        sys.exit(1)
    rows = build()
    (ROOT / "eval" / "questions.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    print(f"{sum(r['answerable'] for r in rows)} answerable + {sum(not r['answerable'] for r in rows)} unanswerable written")
