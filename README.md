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

## Setup

Needs Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
