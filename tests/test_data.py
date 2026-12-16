"""Cleaning rules on made-up rows."""
import numpy as np
import pandas as pd
import pytest

from loan.data import COLUMNS, LIMITS, TARGET, clean, summarise


def loan(loan_id, **changes):
    row = {
        "Loan ID": loan_id, "Customer ID": "c" + loan_id, TARGET: "Fully Paid",
        "Current Loan Amount": 200_000.0, "Term": "Short Term", "Credit Score": 720.0,
        "Annual Income": 1_000_000.0, "Home Ownership": "Rent", "Purpose": "other",
        "Monthly Debt": 10_000.0, "Current Credit Balance": 100_000.0,
        "Maximum Open Credit": 300_000.0,
    }
    return dict.fromkeys(COLUMNS, 1.0) | row | changes


def test_clean():
    repeated = loan("a", **{"Credit Score": np.nan, "Current Loan Amount": 99_999_999.0})
    raw = pd.DataFrame([
        repeated,
        repeated,                                                   # exact duplicate
        loan("a", **{"Credit Score": 7100.0}),                      # fills the gaps of the first copy
        loan("b", **{"Current Loan Amount": 99_999_999.0}),         # placeholder only
        loan("c", **{"Annual Income": 50_000_000.0}),               # outlier
        loan("d", **{TARGET: "Charged Off", "Home Ownership": "HaveMortgage", "Purpose": "Other"}),
        {name: np.nan for name in loan("e")},                       # empty row
    ])

    df, counts = clean(raw)

    assert list(counts.values()) == [7, 6, 5, 4, 3, 2]
    assert df["Credit Score"].tolist() == [710.0, 720.0]
    assert df["Current Loan Amount"].tolist() == [200_000.0, 200_000.0]
    assert df[TARGET].tolist() == [0, 1]
    assert df["Home Ownership"].tolist() == ["Rent", "Home Mortgage"]
    assert df["Purpose"].tolist() == ["other", "other"]
    assert not {"Loan ID", "Customer ID"} & set(df.columns)


def test_values_on_the_boundary_are_kept():
    edge = loan("a", **{"Credit Score": 850.0, "Annual Income": float(LIMITS["Annual Income"]),
                        "Purpose": "small_business"})

    df, _ = clean(pd.DataFrame([edge]))

    assert df["Credit Score"].tolist() == [850.0]
    assert df["Purpose"].tolist() == ["small business"]


@pytest.mark.parametrize("rows, message", [
    ([loan("a", **{TARGET: "Current"})], "Unexpected Loan Status"),
    ([loan("a", **{"Loan ID": np.nan})], "no Loan ID"),
    ([loan("a"), loan("a", **{TARGET: "Charged Off"})], "disagree"),
    ([loan("a"), loan("b", **{"Customer ID": "ca"})], "several loans"),
])
def test_bad_input_is_refused(rows, message):
    with pytest.raises(ValueError, match=message):
        clean(pd.DataFrame(rows))


def test_missing_column_is_named():
    with pytest.raises(ValueError, match="Term"):
        clean(pd.DataFrame([loan("a")]).drop(columns="Term"))


def test_every_loan_is_in_a_group():
    rows = [loan(str(i), **{"Current Loan Amount": 1000.0 * (i + 1), "Annual Income": 5000.0 * (i + 1)})
            for i in range(10)]
    rows[0] |= {"Credit Score": np.nan, "Annual Income": np.nan}
    df, counts = clean(pd.DataFrame(rows))

    summary = summarise(df, counts)

    for name, groups in summary.items():
        if name.startswith("by_"):
            assert sum(g["loans"] for g in groups) == len(df), name
    assert summary["by_credit_score"][-1]["group"] == "missing"
