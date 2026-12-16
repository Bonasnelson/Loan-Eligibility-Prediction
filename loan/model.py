"""Split the loans and prepare the features.

python -m loan.model    print the split and feature counts
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from loan.data import COLUMNS, TARGET, clean, load

SEED = 42
TEST_SHARE = 0.2
MIN_CATEGORY = 100  # rarer categories share one dummy column
CATEGORICAL = ["Term", "Years in current job", "Home Ownership", "Purpose"]
NUMERIC = [c for c in COLUMNS if c not in {"Loan ID", "Customer ID", TARGET, *CATEGORICAL}]


def split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """X train, X holdout, y train, y holdout. clean() gives one row per customer."""
    return train_test_split(df[NUMERIC + CATEGORICAL], df[TARGET], test_size=TEST_SHARE,
                            stratify=df[TARGET], random_state=SEED)


def none_to_nan(X: pd.DataFrame) -> pd.DataFrame:
    """The imputer only treats NaN as blank, but a form or JSON sends None."""
    return X.where(X.notna(), np.nan)


def preprocessor() -> ColumnTransformer:
    """Unfitted. Put it in a pipeline so it only ever learns from training rows."""
    # The indicator matters: a blank "months since last delinquent" means something.
    numeric = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    categorical = make_pipeline(
        FunctionTransformer(none_to_nan, feature_names_out="one-to-one"),
        SimpleImputer(strategy="constant", fill_value="missing"),
        OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=MIN_CATEGORY,
                      sparse_output=False),
    )
    return ColumnTransformer([("numeric", numeric, NUMERIC), ("categorical", categorical, CATEGORICAL)])


def main() -> None:
    df, _ = clean(load())
    X_train, X_test, y_train, y_test = split(df)
    prepare = preprocessor()
    train = prepare.fit_transform(X_train)
    holdout = prepare.transform(X_test)
    print(f"train   {train.shape[0]:6d} rows, charged off {y_train.mean():.3f}")
    print(f"holdout {holdout.shape[0]:6d} rows, charged off {y_test.mean():.3f}")
    print(f"{len(NUMERIC)} numeric and {len(CATEGORICAL)} categorical columns become {train.shape[1]} features")


if __name__ == "__main__":
    main()
