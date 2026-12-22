# 🚔 Indian Crime Data Analytics & Machine Learning Platform

A full-featured Streamlit dashboard for analyzing, visualizing, and predicting crime trends across Indian states and districts. Includes EDA, ML prediction, clustering, trend analysis, and exportable filters.

---

## 🌟 Features

### 📊 Data Overview
- Dataset summary & statistics  
- Missing value detection  
- Automatic TOTAL_IPC generation  
- Cleaned columns & structure preview  

### 🔍 Exploratory Data Analysis
- Crime distribution charts  
- State-wise & district-wise analysis  
- Correlation heatmap  
- Year-wise trends  

### 🤖 Machine Learning – Crime Prediction
- Random Forest & Gradient Boosting models  
- MAE, RMSE, R² Score evaluation  
- Prediction vs Actual graph  
- Feature importance charts  

### 🗺 State Clustering
- K-Means clustering  
- PCA-based 2D visualization  
- States grouped by crime pattern similarity  

### 📈 Crime Trends
- Year-wise trends for selected crime types  
- Top states ranking  
- Multi-crime year comparison  

### 🛠 Custom Analysis
- Compare multiple states  
- Compare crime categories  
- Apply filters (year/state)  
- Export filtered data  

---

## 🧠 Tech Stack

| Component | Technology |
|----------|------------|
| UI | Streamlit |
| Data Processing | Pandas, NumPy |
| Visualizations | Plotly, Seaborn, Matplotlib |
| Machine Learning | Scikit-learn (RF, GB, KMeans, PCA) |
| File Support | CSV Upload |

---

## 📦 Installation

### 1️⃣ Clone the repository
```bash
git clone https://github.com/umangjzx/Indian-Crime-Data-Analytics-ML-Platform.git
cd yourrepo

---

## v2: analytics API (`crimeintel/`)

```bash
pip install -r requirements-api.txt
python -m crimeintel.api        # http://127.0.0.1:8000/docs
# POST /analyze  {"csv": "<NCRB-style CSV text>", "clusters": 4}
```

Returns the latest-year top states, **year-on-year anomalies** (robust z-score over all districts, small bases skipped), a **rolling-origin forecast check** against naive baselines, next-year forecasts for the top districts, **state clusters by crime mix**, and a brief. An optional LLM (`LLM_PROVIDER`: Ollama, Groq, Gemini, OpenRouter; see `.env.example`) may reword the brief but must keep every number and add none, otherwise the computed text is returned.

### What the dashboard's "Crime Prediction" page actually does

It predicts `TOTAL_IPC` from the individual crime columns, but `TOTAL_IPC` **is** the sum of those columns (the app builds it that way). That is the target computed from its own inputs, so the reported R2 is close to 1 and means nothing. Demonstrated on a synthetic NCRB-shaped table (the real NCRB file was not available in this checkout, so this shows the mechanism, not the real data's number): same recipe gives R2 = 0.998. Related issues in `app.py`:

- The sum is taken over **every numeric column except YEAR**, so a file that already has aggregate columns is double-counted; rows named `TOTAL`/`ZZ TOTAL` are not removed, so states are double-counted too. `crimeintel.data.clean` drops aggregate rows, never sums aggregate columns, and collapses duplicate rows.
- Random train/test split of district-years lets the same district appear on both sides. The v2 forecast trains on years `< Y` and tests on year `Y` (rolling origin) and compares with "same as last year" and "3-year mean".
- State clustering used raw totals, so it mostly groups states by size. v2 clusters on each state's crime **mix** (shares).
- No population data, so everything is counts, not rates. The API says so in every response.

On the synthetic table the gradient-boosting model does **not** clearly beat the 3-year-mean baseline (12.6% vs 12.1% MAPE); expect that to be true on real data too unless there are real trends, which is why the baseline is always shown. Crime statistics reflect reporting practices as well as crime; do not use for decisions about individuals or communities.

The Streamlit app (`app.py`) is unchanged.

```bash
pip install -r requirements-dev.txt && python -m pytest     # 11 tests, synthetic data
```
