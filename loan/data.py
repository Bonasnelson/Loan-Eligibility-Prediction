"""Load, clean and summarise the loan data. Never prints individual records.

python -m loan.data            clean, print row counts, write models/eda.json
python -m loan.data --profile  column summary of the raw file
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "credit_train.csv"
EDA_JSON = ROOT / "models" / "eda.json"
TARGET = "Loan Status"
STATUSES = {"Charged Off": 1, "Fully Paid": 0}
COLUMNS = [
    "Loan ID", "Customer ID", TARGET, "Current Loan Amount", "Term", "Credit Score",
    "Annual Income", "Years in current job", "Home Ownership", "Purpose", "Monthly Debt",
    "Years of Credit History", "Months since last delinquent", "Number of Open Accounts",
    "Number of Credit Problems", "Current Credit Balance", "Maximum Open Credit",
    "Bankruptcies", "Tax Liens",
]
PLACEHOLDER_AMOUNT = 99_999_999
CATEGORICAL = ["Term", "Years in current job", "Home Ownership", "Purpose"]
# Fixed upper limits, well above the 99th percentile. The app also uses them to check input.
LIMITS = {
    "Annual Income": 10_000_000,
    "Monthly Debt": 150_000,
    "Current Credit Balance": 5_000_000,
    "Maximum Open Credit": 20_000_000,
}


def load(path: Path = CSV) -> pd.DataFrame:
    if not Path(path).exists():
        raise SystemExit(f"Missing {path}. See README.md for where to download it.")
    return pd.read_csv(path)


def tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Fixes that need only the row itself, so uploaded files get the same ones as the training data."""
    df = df.copy()
    # Both of these give away the target if left in: see README.md.
    score = df["Credit Score"]
    df["Credit Score"] = score.where(~(score > 850), score / 10)
    amount = df["Current Loan Amount"]
    df["Current Loan Amount"] = amount.where(amount != PLACEHOLDER_AMOUNT)
    df["Home Ownership"] = df["Home Ownership"].replace("HaveMortgage", "Home Mortgage")
    df["Purpose"] = df["Purpose"].str.lower().str.replace("_", " ")
    return df


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """One row per loan, target as 1 = charged off, plus the row count after each step."""
    absent = sorted(set(COLUMNS) - set(raw.columns))
    if absent:
        raise ValueError(f"Columns missing from the data: {absent}")
    counts = {"raw": len(raw)}
    df = raw.dropna(how="all")
    counts["after empty rows"] = len(df)
    df = df.drop_duplicates()
    counts["after exact duplicates"] = len(df)
    df = tidy(df)

    if df["Loan ID"].isna().any():
        raise ValueError(f"{df['Loan ID'].isna().sum()} rows have no Loan ID")
    unknown = set(df[TARGET].unique()) - set(STATUSES)
    if unknown:
        raise ValueError(f"Unexpected {TARGET} values: {sorted(map(str, unknown))}")
    conflicts = (df.groupby("Loan ID").nunique() > 1).sum()
    if conflicts.any():
        raise ValueError(f"Copies of a loan disagree: {conflicts[conflicts > 0].to_dict()}")

    # Copies of a loan fill each other's gaps; first() takes the first value present per column.
    df = df.groupby("Loan ID", sort=False).first().reset_index()
    counts["after merging repeated loan ids"] = len(df)
    df = df.dropna(subset=["Current Loan Amount"])
    counts["after placeholder loan amounts"] = len(df)
    for column, limit in LIMITS.items():
        df = df[~(df[column] > limit)]
    counts["after outliers"] = len(df)

    # One row per customer means a random split cannot put a customer on both sides.
    if not df["Customer ID"].is_unique:
        raise ValueError("A customer has several loans: split by Customer ID instead")
    df = df.drop(columns=["Loan ID", "Customer ID"])
    df[TARGET] = df[TARGET].map(STATUSES).astype(int)
    return df.reset_index(drop=True), counts


def _natural(value: str) -> tuple:
    """Puts "< 1 year", "2 years" and "10+ years" in that order."""
    text = str(value)
    return int("".join(filter(str.isdigit, text)) or 0), not text.startswith("<"), text


def _rates(df: pd.DataFrame, key: pd.Series) -> list[dict]:
    table = df.groupby(key, observed=True, dropna=False)[TARGET].agg(["size", "mean"])
    return [{"group": "missing" if pd.isna(g) else str(g), "loans": int(r["size"]), "charged_off": round(float(r["mean"]), 4)}
            for g, r in table.iterrows()]


def summarise(df: pd.DataFrame, counts: dict[str, int]) -> dict:
    """Aggregates for the web page."""
    score_bands = pd.cut(df["Credit Score"], [0, 650, 700, 720, 740, 850],
                         labels=["650 or less", "651-700", "701-720", "721-740", "741-850"])
    return {
        "categories": {c: sorted(df[c].dropna().unique().tolist(), key=_natural) for c in CATEGORICAL},
        "steps": counts,
        "charged_off": round(float(df[TARGET].mean()), 4),
        "by_credit_score": _rates(df, score_bands),
        "by_term": _rates(df, df["Term"]),
        "by_home_ownership": _rates(df, df["Home Ownership"]),
        "by_loan_amount": _rates(df, pd.qcut(df["Current Loan Amount"], 5, labels=[
            "lowest fifth", "second", "middle", "fourth", "highest fifth"])),
        "by_annual_income": _rates(df, pd.qcut(df["Annual Income"], 5, labels=[
            "lowest fifth", "second", "middle", "fourth", "highest fifth"])),
    }


def profile(df: pd.DataFrame) -> None:
    print(f"rows {len(df)}, columns {df.shape[1]}, exact duplicate rows {df.duplicated().sum()}")
    for name in df.columns:
        col = df[name]
        line = f"{name} [{col.dtype}] missing {col.isna().sum()} unique {col.nunique()}"
        if pd.api.types.is_numeric_dtype(col):
            q = col.quantile([0, 0.01, 0.5, 0.99, 1])
            print(line, "| min p1 median p99 max:", " ".join(f"{v:g}" for v in q))
        elif col.nunique() <= 30:
            print(line, "|", col.value_counts().to_dict())
        else:
            print(line)


def main() -> None:
    if "--profile" in sys.argv:
        profile(load())
        return
    df, counts = clean(load())
    for step, rows in counts.items():
        print(f"{step:34s}{rows:8d}")
    summary = summarise(df, counts)
    EDA_JSON.parent.mkdir(exist_ok=True)
    EDA_JSON.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"charged off rate {summary['charged_off']}")
    for name, rows in summary.items():
        if name.startswith("by_"):
            print(f"\n{name}")
            for r in rows:
                print(f"  {r['group']:18s}{r['loans']:7d}  {r['charged_off']:.3f}")
    print("\nleak check: charged off rate where a value is missing / present")
    for column in df.columns.drop(TARGET):
        missing = df[column].isna()
        if missing.sum() >= 100:
            print(f"  {column:32s}{df.loc[missing, TARGET].mean():.3f} / {df.loc[~missing, TARGET].mean():.3f}")


if __name__ == "__main__":
    main()
