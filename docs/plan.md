# Plan: Loan Eligibility Prediction

Status: In progress. Approved: 2026-12-16

## Problem and outcome
A loan officer wants to know whether an applicant is likely to repay. Outcome: a trained model with an honest score on data it never saw, and a local web page to inspect it and score one applicant.

## Data
Kaggle "Bank Loan Status Dataset" (`zaurbegiev/my-dataset`), file `data/credit_train.csv`. Target: `Loan Status`, Fully Paid or Charged Off.

To check on the real file (from memory): about 100,000 rows, duplicates, credit scores above 850, a `99999999` placeholder in loan amount, about 3 in 4 loans fully paid. The placeholder, and missing values in score and income, may give away the answer. Test before modelling.

## Scope
In: the five phases, a web app, a manual retrain command with an optional schedule switched off.
Out: any active schedule, deployment, user accounts, commits and pushes (unless asked).

## Requirements
| ID | Requirement | Acceptance criterion |
|---|---|---|
| R1 | Cleaning and EDA | Row counts printed before and after removing duplicates and outliers; summary figures written for the page |
| R2 | Features | Imputation and dummy variables fitted on training data only |
| R3 | Models | Logistic regression (baseline), random forest, Gradient Boosting, XGBoost, compared by ROC AUC with spread across folds |
| R4 | SMOTE | Each model run with and without it, on training folds only |
| R5 | Prediction | Form returns a probability and a decision; bad input gets a clear message |
| R6 | Retraining | `python train.py` retrains. `--install-schedule` creates a Windows scheduled task; nothing is scheduled unless run |

## Design
- Python 3.12 in `.venv`. pandas, scikit-learn, xgboost, imbalanced-learn, joblib, flask, pytest.
- Flask serves the static page and `POST /api/predict`, localhost only.
- Plain HTML, CSS, JavaScript. No build step. SVG charts.
- `loan/data.py`, `loan/model.py`, `train.py`, `app.py`, `web/`, `models/` (ignored), `tests/`.
- Hold out 20% once, each customer on one side only. Model and threshold chosen by 5-fold cross-validation on the rest. Report holdout ROC AUC, precision and recall for charged-off loans, confusion matrix. Calibrate probabilities.

## UI direction
- Product: estimates whether a loan applicant is likely to repay, for a loan officer.
- Character: exact, sober, plain-spoken.
- World: a bank ledger. Neutral surfaces, one ink-blue accent.
- Moments: the ROC chart, and the applicant result on a score scale.
- Signature: the decision threshold mark, the same on the score scale and the ROC chart.

One page, three sections: Data, Models, Score an applicant.

## Phases
| Phase | Deliverable | Verified by | Status |
|---|---|---|---|
| 1 Framing | README, environment | Imports succeed | Done 2026-12-16 |
| 2 Data and EDA | `loan/data.py`, summary | Tests on synthetic sample; row counts | Done 2026-12-16 |
| 3 Features | Pipeline and split | No customer on both sides; nothing fitted on holdout | Done 2026-12-16 |
| 4 Models | `train.py`, `metrics.json` | Baseline beaten or said plainly if not | Done 2026-12-16 |
| 5 SMOTE, app, retraining | Comparison, web app, schedule option | API tests, page tried in a browser | Done 2026-12-16 |

## Reviews
- Code review after each of phases 2 to 5; fix real findings first.
- Security review after phase 5: input validation, localhost binding, debug off, safe output on the page, only own model files loaded.

## Risks
- Data covers approved loans only: say so in README and page.
- Leaking columns: test and drop.
- Fairness: a demo, not for real lending decisions.
- Form input is not logged; localhost only.
