# Loan Eligibility Prediction

Estimates whether a loan applicant is likely to repay, to help a loan officer review an application. It is a demo, not a system for real lending decisions.

## The problem

A lender that approves a loan which is later charged off loses money. A lender that rejects a good applicant loses the business. The model estimates the chance that a loan ends as charged off, and the officer decides.

- **Task:** binary classification.
- **Target:** `Loan Status`, `Charged Off` (1) or `Fully Paid` (0).
- **Unit:** one loan application, using what is known when it is made.
- **Main metric:** ROC AUC, with precision and recall for charged-off loans.
- **Baseline:** logistic regression.

**Limit:** the data only holds loans that were approved. It says nothing about how rejected applicants would have repaid.

## Data

Download `credit_train.csv` from the Kaggle "Bank Loan Status Dataset" (`zaurbegiev/my-dataset`) and put it in `data/`. The file is not committed.

## Cleaning

`python -m loan.data` takes 100,514 rows to 73,941 loans, 30.6% of them charged off.

| Step | Rows left |
|---|---|
| Raw file | 100,514 |
| Remove empty rows | 100,000 |
| Remove exact duplicates | 89,785 |
| Merge repeated loan ids | 81,999 |
| Drop loans with only a placeholder amount | 74,094 |
| Drop outliers (limits in `loan/data.py`) | 73,941 |

Two values in the raw file give away the answer, so both are fixed before modelling:

- **Credit score above 850:** all 4,551 such rows are charged off. They look like a ten-times scale error and are divided by 10.
- **Loan amount `99999999`:** all 11,484 such rows are fully paid. The placeholder is removed, and a loan with no other amount is dropped. This raises the share of charged-off loans from 25% to 31%.

Some loan ids appear twice, each copy filling the other's gaps. They are merged into one row.

## Features

`python -m loan.model` splits the loans 80/20 with the same share of charged-off loans on both sides: 59,152 to train on and 14,789 held back. Each customer has one loan, so none is on both sides.

Missing numbers get the training median plus a flag, numbers are scaled, and the four categories become dummy columns, with rare values sharing one. This gives 46 features, all learned from the training rows only.

## What goes with charge-off

| Factor | Charged off |
|---|---|
| Credit score 650 or less, compared with 741 to 850 | 47% and 18% |
| Long term, compared with short term | 42% and 26% |
| Lowest fifth of income, compared with highest | 35% and 23% |
| Renting, compared with a home mortgage | 34% and 28% |
| Highest fifth of loan amount, compared with lowest | 35% and 27% |

These are associations in approved loans, not causes.

## Models

`train.py` compares four models, each with and without SMOTE, by 5-fold cross-validation on the 59,152 training loans. SMOTE is applied to the training folds only, and a model trained with it is calibrated before it is compared. ± is the standard deviation across the folds.

| Model | ROC AUC | With SMOTE |
|---|---|---|
| Logistic regression (baseline) | 0.650 ±0.003 | 0.649 ±0.003 |
| Random forest | 0.665 ±0.003 | 0.654 ±0.003 |
| Gradient boosting | 0.669 ±0.001 | 0.659 ±0.002 |
| XGBoost | 0.670 ±0.002 | 0.660 ±0.002 |

SMOTE did not help any model, so the saved model is XGBoost without it. This was plain SMOTE applied to the encoded columns, so a made-up loan can have a category that is only partly set; SMOTENC, which handles categories, was not tried.

The saved model flags a loan as higher risk when the estimated chance of charge-off is 29.8% or more, a threshold also chosen on the training loans. Sorted by that chance into ten equal groups, the training loans' expected and observed charge-off shares differ by about 0.9 of a percentage point at most, using predictions from folds the model was not fitted on.

On the 14,789 loans held back:

| Measure | Value | 95% interval |
|---|---|---|
| ROC AUC (baseline 0.648) | 0.669 | 0.661 to 0.678 |
| Charged-off loans caught (recall) | 65% | 63% to 66% |
| Flagged loans that were charged off (precision) | 41% | 40% to 42% |

The model ranks risk only modestly well. Of 10,268 repaid loans held back, it flagged 4,183.

## Setup

Needs Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

```powershell
.\.venv\Scripts\python.exe train.py       # clean the data, compare the models, save the chosen one
.\.venv\Scripts\python.exe app.py         # web page on http://127.0.0.1:5000
.\.venv\Scripts\python.exe -m pytest -q   # tests
```

The site has five pages: Overview, Data, Models, Score (one applicant, nothing stored) and Clients. It listens on this computer only, has no user accounts and does not log what is typed into its forms.

## Why a score

The Score page, and "Why" beside a saved client, list the five loan answers that moved the model's score most, each marked as raising or lowering the risk. They come from XGBoost's own breakdown of that one prediction. They show what the model used, not what causes a loan to fail, so they are not reasons to give an applicant. Only an XGBoost model trained without SMOTE has them. A client's reasons are worked out when asked, with the model the app has loaded.

## Scoring a whole file

"Score a whole file", linked from the Score page, takes a CSV with the column names and wording of the Kaggle files and gives back a CSV with each row's chance of charge-off, or why it was not scored. It takes up to 5 MB and 20,000 rows, holds the file in memory only and copies nothing from it into the results except a plain Loan ID.

Of the 10,000 rows in `credit_test.csv`, 8,852 are scored. In 1,133 of the others the loan amount is the `99999999` placeholder; the model never trained on such rows.

## Clients

A client has a name, an optional phone and email, the loan answers and their latest score. Clients can be added, searched, changed and deleted. Saving one scores it again, so a score stays as it was until the next save, even after retraining.

They are kept in `instance/clients.db`, which is not committed. The file is **not encrypted** and there is no login: use made-up details only. To start over, stop the app and delete the file.

To fill an empty list with 25 sample clients, run `.\.venv\Scripts\python.exe sample_clients.py`. Their loan answers are rows of the CSV that the model did not train on; the names, phone numbers and emails are made up.

## Retraining

Run `train.py` again, then restart `app.py`. Nothing is retrained automatically.

On Windows, `train.py --install-schedule` creates a task that retrains monthly at 09:00, and `train.py --remove-schedule` deletes it. These two options are covered by tests with the Windows command replaced, and have not been run against the real Task Scheduler.

The app loads `models/model.joblib`, and loading such a file can run code, so only use one that `train.py` made on your computer.
