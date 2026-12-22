# 💰 Lending Club Loan Risk Analysis using Machine Learning

This project performs detailed analysis, prediction, and risk assessment of Lending Club loan applications using advanced machine learning techniques like **Logistic Regression**, **Random Forest**, and **XGBoost** with hyperparameter tuning and SMOTE for class imbalance.

---

## 🎯 Objective

To build a robust ML pipeline that:
- Predicts loan approval outcomes
- Evaluates credit risk
- Categorizes loans as **Low**, **Medium**, or **High Risk**
- Visualizes loan trends and feature importance

---

## 📂 Dataset

- 📄 **File**: `lending_club_loan_two.csv`
- 📌 **Columns used**:
  - `loan_amnt`, `term`, `int_rate`, `installment`, `grade`, `emp_length`
  - `home_ownership`, `annual_inc`, `verification_status`, `purpose`, `dti`
  - `loan_status` (target)

---

## 🛠️ Technologies & Libraries

- **Python 3.x**
- **Pandas**, **NumPy** for data manipulation
- **Matplotlib**, **Seaborn** for visualization
- **Scikit-learn** for ML models
- **XGBoost** for tuned gradient boosting
- **Imbalanced-learn (SMOTE)** for handling imbalance
- **LabelEncoder**, **StandardScaler**, **RandomizedSearchCV**

---

## 📊 Features Implemented

✅ Preprocessing  
✅ Label encoding of categorical variables  
✅ SMOTE for class balancing  
✅ Feature scaling  
✅ Train-test split  
✅ Models: Logistic Regression, Random Forest, Tuned XGBoost  
✅ Classification reports + confusion matrix  
✅ ROC-AUC curves  
✅ Risk scoring system (Low, Medium, High)  
✅ Risk visualization  
✅ Correlation analysis  
✅ Export to CSV

---

## 🔍 Model Evaluation

Each model is evaluated using:
- **Accuracy**
- **Classification report**
- **Confusion matrix**
- **ROC-AUC curve**

XGBoost undergoes **hyperparameter tuning** using `RandomizedSearchCV`.

---

## 📉 Visualizations Included

- 📌 Confusion Matrix (XGBoost)
- 📌 Risk Distribution Bar Chart
- 📌 Box Plot: Interest Rate vs Loan Status
- 📌 Count Plot: Loan Purpose
- 📌 Stacked Histogram: Home Ownership vs Loan Status
- 📌 Correlation Heatmap
- 📌 KDE Plot: Annual Income vs Loan Amount
- 📌 Pie Chart: Loan Status
- 📌 Violin Plot: Loan Amount by Grade
- 📌 Feature Importance (Random Forest)
- 📌 ROC Curves for all models

---

## 🧪 Risk Scoring System

Uses `predict_proba()` from XGBoost to assign:
- **Low Risk** (0.0 – 0.33)
- **Medium Risk** (0.34 – 0.66)
- **High Risk** (0.67 – 1.0)

```python
sample_data = np.array([[15000, 1, 12.5, 500, 2, 5, 1, 60000, 1, 3, 18]])
results = predict_risk_with_score(sample_data)

---

## Run

```bash
pip install -r requirements.txt
# Download lending_club_loan_two.csv (Kaggle: "Lending Club Loan Data") and point to it:
export LENDING_CLUB_CSV=path/to/lending_club_loan_two.csv   # PowerShell: $env:LENDING_CLUB_CSV="..."
python LendingCLubEda.py   # exploratory analysis
python LendingClub.py      # modelling
```

---

## v2: leak-free risk model and API (`lending/`)

```bash
pip install -r requirements-api.txt
python -m lending.train --csv lending_club_loan_two.csv     # temporal evaluation, then fits and saves the model
python -m lending.api                                       # http://127.0.0.1:8000/docs  (POST /score)
```

`/score` returns the default probability, a Low/Medium/High band (P(default) < 15% / < 30% / above), the top reasons (what-if: the change when that feature is set to a typical value) and a plain-language explanation. With `LLM_PROVIDER` set (Ollama, Groq, Gemini, OpenRouter; see `.env.example`) an LLM may reword the explanation from the band and factor names only; if it drops the band the rule text is used. Saved models are sha256-checked before loading.

### Why the original script's numbers were misleading (measured on the 396k-loan file)

| Issue in `LendingClub.py` | Effect |
|---|---|
| SMOTE is applied **before** the train/test split, so synthetic copies of training rows land in the test set | Same recipe, 80k-row sample, Random Forest: **AUC 0.893 with the leak vs 0.654 when split first** |
| `LabelEncoder` makes Charged Off = 0, Fully Paid = 1, and `predict_proba[:, 1]` is then labelled "risk" | The risk score was **inverted**: the safest borrowers were shown as "High Risk" |
| Accuracy as the headline on an 80/20 class split | Always predicting "Fully Paid" already scores ~80%; the honest split-first model scored 72.9% accuracy |
| Random split on loans from 2007-2016 | A model should be judged on later loans than it trained on |
| Nominal categories (home ownership, purpose) integer-coded | Imposes a meaningless order |

The v2 pipeline fixes these: one-hot encoding and imputation inside the sklearn pipeline (fit on training rows only), class weighting instead of SMOTE, target = default (Charged Off = 1), and a **temporal split** (train on earlier loans, test on later ones). Only fields known at origination are used.

Out-of-time results on the real file (316,824 train / 79,206 test loans, default rate 20%):

| Model | ROC-AUC | PR-AUC | Brier |
|---|---|---|---|
| Grade only | 0.686 | 0.319 | 0.180 |
| Logistic regression | 0.711 | 0.365 | 0.237 |
| Gradient boosting (served) | **0.722** | **0.383** | **0.145** |

So the realistic ceiling here is about 0.72 AUC: the model adds a little over lender grade. It is a statistical estimate, not a credit decision, and has not been audited for fairness; do not use it for real lending.

The original scripts (`LendingClub.py`, `LendingCLubEda.py`) are kept unchanged for reference.

```bash
pip install -r requirements-dev.txt && python -m pytest     # 12 tests on synthetic data, no CSV needed
```
