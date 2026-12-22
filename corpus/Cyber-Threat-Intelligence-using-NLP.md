# 🛡️ Cyber Threat Intelligence using NLP

Extract IOCs (Indicators of Compromise), vulnerabilities, and attack patterns from cybersecurity reports, blogs, and articles using NLP and AI-based techniques.

---

## 🚀 Goal

To build an end-to-end AI-powered system that can:
- Extract threat intelligence entities like **IOCs**, **vulnerabilities**, and **attack patterns**
- Summarize threat reports
- Populate a **dynamic threat database**
- Offer insightful **visualizations** and reports for security analysts

---

## 🧠 Technologies Used

- **🧾 Named Entity Recognition**:  
  - `BERT`, `dbmdz/bert-large-cased-finetuned-conll03-english` for entity extraction  
  - Custom models and `spaCy` for preprocessing

- **📚 LLMs + LangChain**:
  - `OpenAI`, `LangChain` for summarization & keyword extraction

- **📄 Data Sources**:
  - MITRE ATT&CK reports, CISA alerts, public cyber threat blogs, etc.

- **📊 Visualization**:
  - `Matplotlib`, `Seaborn`, `Plotly` for insights and attack pattern mapping

- **📦 Backend**:
  - `SQLite` (local DB) for storing IOCs, vulnerabilities, timestamps, and sources

- **🌐 Web Interface**:
  - `Streamlit` for an interactive UI

---

## 🧰 Features

- 📄 Analyze raw text from threat intelligence sources
- 🧠 Extract:
  - IPs, URLs, file hashes (IOCs)
  - CVEs and vulnerabilities
  - Attack techniques and tactics
- 🗂️ Automatically classify and summarize threat documents
- 📈 Visual dashboard with trends and frequency charts
- 📬 Report export in structured format

---

## 🛠️ Installation

1. **Clone the repo**  
   ```bash
   git clone https://github.com/yourusername/cyber-threat-nlp.git
   cd cyber-threat-nlp

---

## v2: lightweight analyst API (`cti/`)

A dependency-light core (no torch or transformers) plus a FastAPI service. The original Streamlit app (`main.py`) is unchanged.

```bash
pip install -r requirements-api.txt
python -m cti.api                      # http://127.0.0.1:8000/docs
curl -X POST localhost:8000/analyze -H "Content-Type: application/json" \
     -d '{"text": "Dropper contacted hxxp://evil[.]com and 185.220.101.4, exploited CVE-2024-3400 (T1059.001)"}'
```

What `/analyze` returns:

- **Indicators**: IPs, domains, URLs, e-mails, MD5/SHA1/SHA256 and CVEs, with validation. Defanged indicators (`hxxp`, `[.]`, `[@]`) are understood; private/reserved IPs, version numbers, file names that look like domains and degenerate hashes are filtered; every indicator is also returned defanged so it is safe to paste into tickets.
- **ATT&CK techniques**: explicit IDs (T1059.001) plus keyword-based suggestions that list the phrase that triggered them.
- **Enrichment** (free, key-less, optional): CISA Known Exploited Vulnerabilities and NVD CVSS. Offline it degrades gracefully and says so.
- **Risk score 0-100 with reasons**, computed deterministically.
- **Brief** (summary + recommended actions): rule-based, or written by a tool-calling LLM agent if `LLM_PROVIDER` is set (see `.env.example`; Ollama is local, Groq/Gemini/OpenRouter have free tiers).

**Trust model.** Threat reports are attacker-controlled text, so the model never sees the raw report, only the structured analysis. It cannot change the risk score, indicators or techniques, and any LLM failure falls back to the rule-based brief.

```bash
pip install -r requirements-dev.txt && python -m pytest      # 13 tests, no network needed
docker build -t cti-api . && docker run -p 8000:8000 cti-api
```
