# 📈 Stock Prediction Dashboard using AI & Technical Analysis

A full-featured Python-based dashboard for stock price prediction using both **machine learning (ML)** and **deep learning (DL)** models, enriched with technical indicators and candlestick visualizations.

## 🚀 Features

- 📊 **Technical Indicator Dashboard**: Visualizes Bollinger Bands, Moving Averages, RSI, and MACD.
- 🕯️ **Candlestick Charts**: Styled charts with volume overlays using `mplfinance`.
- 🔍 **Machine Learning Models**:
  - Linear Regression
  - Support Vector Regression (SVR)
  - Random Forest Regressor
  - XGBoost
- 🧠 **Deep Learning (LSTM)**: Bidirectional LSTM with dropout for time-series prediction.
- 🧮 **Feature Engineering**: Includes volatility, returns, RSI, MACD, Bollinger Bands.
- 📈 **Fundamental Analysis Integration**: Pulls live PE, PB, Beta, etc., via `yfinance`.
- 🧪 **Model Performance Metrics**: MAE, RMSE, MSE with error plots.
- 🧠 **Ensemble Predictions**: Blends model outputs for improved accuracy.
- 🔔 **Buy/Sell Signal Generation**: Based on predictions and indicator crossovers.

## 📌 Installation

```bash
git clone https://github.com/your-username/Stock-Prediction-Dashboard-AI.git
cd Stock-Prediction-Dashboard-AI
pip install -r requirements.txt

---

## v2: honest forecast evaluation API (`stockdash/`)

```bash
pip install -r requirements-api.txt
python -m stockdash.api          # http://127.0.0.1:8000/docs
curl "localhost:8000/evaluate?ticker=AAPL&years=5"
curl "localhost:8000/forecast?ticker=AAPL"
```

`/evaluate` runs an expanding-window **walk-forward** test of next-day log-return models (ridge, gradient boosting) on scale-free features computed only from data up to the close of day *t*, and compares them with the naive forecast, a binomial significance test on direction accuracy, and a long/short strategy after 5 bps trading costs. The verdict (`no edge` / `weak or unconfirmed` / `evidence of edge`) is rule-based; an optional LLM (`LLM_PROVIDER`: Ollama, Groq, Gemini, OpenRouter) may reword the report but the rule text is used if it drops the verdict or gives buy/sell advice. `/forecast` returns the expected next-day return with an 80% interval, which is wider than the expected move by design.

### Why the original script looked accurate but is not a forecast (measured on 5 years of AAPL)

The original predicts the **same day's Close from the same day's Open/High/Low/Volume** plus lags, on raw price levels. That is not a forecast (High and Low are only known after the day ends), and tree models cannot extrapolate raw price levels to new highs. On a chronological 80/20 split:

| Setup | MAPE |
|---|---|
| Original recipe (same-day OHL -> Close, random forest) | 8.29% |
| Naive "yesterday's close" | **1.20%** |
| Honest next-day price forecast, random forest on price levels | 9.21% (naive: 1.19%) |

So the original's models were several times worse than copying yesterday's price, and the scripts never compared against that baseline. Out-of-sample on the same AAPL data, `/evaluate` finds **no edge** from either model: direction accuracy 51.0% (ridge) and 49.2% (gradient boosting) vs 53.8% for always-up (p = 0.54 / 0.63), net Sharpe -0.23 / -1.07 vs buy-and-hold 0.93. That is the expected result for liquid large caps; the tool exists to show it instead of hiding it.

Research only, not financial advice. The original script (`FE PROJECT-LAPTOP-ICGDI1TD.py`) is unchanged.

```bash
pip install -r requirements-dev.txt && python -m pytest     # 11 tests, no network (synthetic prices)
```

### Live prices: cache, freshness, outage handling

Prices come live from Yahoo Finance (`yfinance`, free, no key). A `(ticker, years)` history is now fetched at most once per
`PRICE_TTL_S` (default 900 s) instead of on every request, which is faster and avoids rate limiting. If Yahoo fails, the last good copy is
served and marked `"cache": "stale"` (an unknown ticker still returns 400). Every `/evaluate` and `/forecast` response includes
`data: {cache, age_s, last_bar, business_days_old, stale_data}` so you can see how fresh the last bar is; `stale_data` turns true after 4+ business days.
Yahoo is an unofficial source with no uptime guarantee, and daily bars end at the last close, not the current tick.
