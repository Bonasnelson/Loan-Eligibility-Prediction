"""Split and feature preparation on made-up rows."""
import numpy as np
import pandas as pd

from loan.data import TARGET
from loan.model import CATEGORICAL, NUMERIC, preprocessor, split


def table(rows: int = 500) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    df = pd.DataFrame({c: rng.normal(100, 10, rows) for c in NUMERIC})
    for c in CATEGORICAL:
        df[c] = pd.Series(rng.choice(["x", "y"], rows), dtype="str")
    df[TARGET] = (np.arange(rows) % 4 == 0).astype(int)
    return df


def test_split_keeps_rows_apart_and_classes_balanced():
    df = table()

    X_train, X_test, y_train, y_test = split(df)

    assert not set(X_train.index) & set(X_test.index)
    assert len(X_train) + len(X_test) == len(df)
    assert len(X_test) == 100
    assert y_train.mean() == y_test.mean() == 0.25
    assert TARGET not in X_train.columns
    assert split(df)[1].index.equals(X_test.index)


def test_fit_uses_training_rows_and_accepts_odd_new_values():
    X_train, X_test, _, _ = split(table())
    X_test = X_test.copy()
    X_test[NUMERIC[0]] = 1e9
    X_test["Purpose"] = "never seen"
    prepare = preprocessor().fit(X_train)

    out = prepare.transform(X_test)

    imputer = prepare.named_transformers_["numeric"].named_steps["simpleimputer"]
    assert imputer.statistics_[0] == X_train[NUMERIC[0]].median()
    assert out.shape[1] == prepare.transform(X_train).shape[1]
    assert np.isfinite(out).all()


def test_missing_values_are_filled_and_flagged():
    df = table(1000)  # enough rows for "missing" to pass MIN_CATEGORY
    df.loc[::3, NUMERIC[0]] = np.nan
    df.loc[::3, "Home Ownership"] = None
    X_train, X_test, _, _ = split(df)

    prepare = preprocessor().fit(X_train)

    names = prepare.get_feature_names_out()
    assert any("missingindicator" in n for n in names)
    assert "categorical__Home Ownership_missing" in names
    assert np.isfinite(prepare.transform(X_test)).all()


def test_rare_and_unseen_categories_share_a_column():
    df = table()
    df.loc[:19, "Purpose"] = "rare"
    prepare = preprocessor().fit(df[NUMERIC + CATEGORICAL])
    shared = list(prepare.get_feature_names_out()).index("categorical__Purpose_infrequent_sklearn")
    two = df[NUMERIC + CATEGORICAL].iloc[:2].copy()
    two["Purpose"] = ["rare", "never seen"]

    assert prepare.transform(two)[:, shared].tolist() == [1.0, 1.0]


def test_none_counts_as_blank():
    df = table(1000)
    df.loc[::3, "Home Ownership"] = None
    prepare = preprocessor().fit(df[NUMERIC + CATEGORICAL])
    blank = list(prepare.get_feature_names_out()).index("categorical__Home Ownership_missing")
    one = df[NUMERIC + CATEGORICAL].iloc[[1]].astype(dict.fromkeys(CATEGORICAL, object))
    one["Home Ownership"] = pd.Series([None], index=one.index, dtype=object)

    assert prepare.transform(one)[0, blank] == 1.0
