# Plan: Loan Eligibility Prediction

Status: Phases 1 to 5 done. Client section done. Approved: 2026-12-16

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

Five pages (changed 2026-12-16 from one page): Overview, Data, Models, Score, Clients. Flask templates in `templates/`, styles and scripts in `web/`.

## Phases
| Phase | Deliverable | Verified by | Status |
|---|---|---|---|
| 1 Framing | README, environment | Imports succeed | Done 2026-12-16 |
| 2 Data and EDA | `loan/data.py`, summary | Tests on synthetic sample; row counts | Done 2026-12-16 |
| 3 Features | Pipeline and split | No customer on both sides; nothing fitted on holdout | Done 2026-12-16 |
| 4 Models | `train.py`, `metrics.json` | Baseline beaten or said plainly if not | Done 2026-12-16 |
| 5 SMOTE, app, retraining | Comparison, web app, schedule option | API tests, page tried in a browser | Done 2026-12-16 |

## Client section (approved 2026-12-16)
A loan officer adds, finds, edits and deletes made-up clients, each with their latest score.

| ID | Requirement | Acceptance criterion |
|---|---|---|
| C1 | Add, edit, delete | Name required, phone and email optional; bad input named at its field; delete asks first |
| C2 | Score kept | Saving stores the loan answers, chance of charge-off, higher or lower risk and date |
| C3 | Find | A list narrows as you type a name, phone or email |
| C4 | Keep | Records survive a restart and are never committed |
| C5 | Usable | 390, 768 and 1440 px and keyboard; loading, empty, success and error states |

Design: SQLite in `instance/clients.db` (ignored), `loan/clients.py`, `GET`/`POST /api/clients`, `PUT`/`DELETE /api/clients/<id>`, `web/clients.js`. The server computes every score. A client is saved only when the required loan answers are filled in. Not encrypted, no login.

Out: real people's data, status and notes, score history, import and export.

Added 2026-12-16: `sample_clients.py` fills an empty list from the CSV, with made-up names and contacts.

Done 2026-12-16: tests, page tried in a headless browser, code and security review.

## Score a whole file (approved 2026-12-16)
A CSV of applicants is uploaded at `/score/file` and comes back with a chance of charge-off for each row, or why it was not scored.

| ID | Requirement | Acceptance criterion |
|---|---|---|
| F1 | Score a file | Same row order and same score as the form; rows that fail its checks say why |
| F2 | Safe to take | CSV only, 5 MB and 20,000 rows; nothing saved or logged; other sites cannot post |
| F3 | Safe to give back | No uploaded text in the results except a plain Loan ID |
| F4 | Usable | 390, 768 and 1440 px and keyboard; loading, empty, success and error states |

Design: `loan/files.py`, `POST /api/score-file`, `web/file.js`; `tidy()` in `loan/data.py` cleans training and uploaded rows alike.

Out: saving rows as clients, reasons for each score, Excel files.

Done 2026-12-16: tests, `credit_test.csv` scored, page tried in a headless browser, code and security review.

## Explain each score (approved 2026-12-16)
The loan officer sees which answers moved a score, on the Score page and for a saved client.

| ID | Requirement | Acceptance criterion |
|---|---|---|
| E1 | Explain a score | Five largest effects, each raised or lowered; with the model's start they add up to the score |
| E2 | Saved clients | "Why" shows reasons from the loaded model and says when the score has changed since saving |
| E3 | Honest | Says these are not causes and not reasons to give an applicant |
| E4 | Usable | 390, 768 and 1440 px and keyboard; loading, error and no-reasons states |

Design: `loan/explain.py` (XGBoost `pred_contribs`, no new dependency), `reasons` in `POST /api/predict`, `GET /api/clients/<id>/reasons`. Nothing new is stored.

Out: reasons in the file results, other model types, printed reports.

## Reviews
- Code review after each of phases 2 to 5; fix real findings first.
- Security review after phase 5: input validation, localhost binding, debug off, safe output on the page, only own model files loaded.

## Risks
- Data covers approved loans only: say so in README and page.
- Leaking columns: test and drop.
- Fairness: a demo, not for real lending decisions.
- Form input is not logged; localhost only.
