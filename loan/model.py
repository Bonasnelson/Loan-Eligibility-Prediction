"""Split the loans, prepare the features and define the models.

python -m loan.model    print the split and feature counts
"""
import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from imblearn.pipeline import Pipeline
from sklearn.base import BaseEstimator
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from loan.data import CATEGORICAL, COLUMNS, TARGET, clean, load

SEED = 42
TEST_SHARE = 0.2
MIN_CATEGORY = 100  # rarer categories share one dummy column
NUMERIC = [c for c in COLUMNS if c not in {"Loan ID", "Customer ID", TARGET, *CATEGORICAL}]


def split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """X train, X holdout, y train, y holdout. clean() gives one row per customer."""
    return train_test_split(df[NUMERIC + CATEGORICAL], df[TARGET], test_size=TEST_SHARE,
                            stratify=df[TARGET], random_state=SEED)


def frame(rows: list[dict]) -> pd.DataFrame:
    """Checked answers as the model expects them: None in a number column becomes NaN."""
    return pd.DataFrame(rows, columns=NUMERIC + CATEGORICAL).astype(dict.fromkeys(NUMERIC, float))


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


def models() -> dict[str, BaseEstimator]:
    """Fixed, untuned settings. The first one is the baseline."""
    return {
        "Logistic regression": LogisticRegression(max_iter=1000),
        "Random forest": RandomForestClassifier(
            n_estimators=300, min_samples_leaf=20, n_jobs=-1, random_state=SEED),
        "Gradient boosting": GradientBoostingClassifier(
            n_estimators=200, max_depth=3, learning_rate=0.1, random_state=SEED),
        "XGBoost": XGBClassifier(
            n_estimators=300, max_depth=4, learning_rate=0.05, n_jobs=-1, random_state=SEED),
    }


def pipeline(estimator: BaseEstimator, smote: bool = False) -> Pipeline:
    """With smote, made-up charged-off rows are added while fitting and never while predicting."""
    balance = [("balance", SMOTE(random_state=SEED))] if smote else []
    return Pipeline([("prepare", preprocessor()), *balance, ("model", estimator)])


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
