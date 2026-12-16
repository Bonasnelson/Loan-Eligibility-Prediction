"""The breakdown of a score, with small models on made-up rows."""
import math
import shutil

import joblib
import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

from app import create_app
from loan import explain
from loan.data import TARGET
from loan.model import CATEGORICAL, NUMERIC, frame, pipeline
from tests.test_app import applicant, models  # noqa: F401  (models is a fixture)
from tests.test_model import table
from train import build


def fitted(estimator):
    """Rows with blanks and a pattern to learn, so that there is something to explain."""
    df = table()
    df.loc[::7, "Credit Score"] = np.nan
    df.loc[::5, "Purpose"] = None
    df[TARGET] = ((df["Monthly Debt"] > 105) | df["Credit Score"].isna() | (df["Term"] == "x")).astype(int)
    return pipeline(estimator).fit(df[NUMERIC + CATEGORICAL], df[TARGET])


@pytest.fixture(scope="module")
def boosted():
    return fitted(XGBClassifier(n_estimators=20, max_depth=3, random_state=0))


@pytest.fixture(scope="module")
def folder(models, boosted, tmp_path_factory):  # noqa: F811
    """The shared made-up model files with an XGBoost model in place of the logistic one."""
    path = tmp_path_factory.mktemp("boosted")
    saved = joblib.load(shutil.copy(models / "model.joblib", path))
    joblib.dump(saved | {"model": boosted}, path / "model.joblib")
    return path


@pytest.mark.parametrize("changes", [{}, {"Credit Score": None, "Purpose": None, "Term": "y"}])
def test_the_parts_add_up_to_the_score(boosted, changes):
    row = applicant(**changes)

    effects, start = explain.contributions(boosted, row)

    assert list(effects) == NUMERIC + CATEGORICAL
    chance = boosted.predict_proba(frame([row]))[0, 1]
    assert 1 / (1 + math.exp(-(start + sum(effects.values())))) == pytest.approx(chance, abs=1e-5)


def test_reasons_are_the_largest_first_with_the_answer_given(boosted):
    row = applicant(**{"Credit Score": None})
    effects = explain.contributions(boosted, row)[0]

    reasons = explain.reasons(boosted, row)

    sizes = [abs(reason["effect"]) for reason in reasons]
    assert 0 < len(reasons) <= explain.TOP
    assert sizes == sorted(sizes, reverse=True)
    assert sizes[0] == max(map(abs, effects.values()))
    assert all(reason["value"] == row[reason["name"]] and reason["effect"] for reason in reasons)


def test_another_kind_of_model_gives_no_reasons():
    assert explain.reasons(fitted(LogisticRegression()), applicant()) is None


def test_a_smote_model_gives_no_reasons():
    """train.py saves a SMOTE variant inside a calibrating wrapper."""
    assert explain.reasons(build("XGBoost", smote=True), applicant()) is None


@pytest.mark.parametrize("feature, name", [
    ("numeric__Credit Score", "Credit Score"),
    ("numeric__missingindicator_Months since last delinquent", "Months since last delinquent"),
    ("categorical__Home Ownership_Own Home", "Home Ownership"),
    ("categorical__Purpose_infrequent_sklearn", "Purpose"),
])
def test_a_model_column_is_traced_to_its_question(feature, name):
    assert explain.question(feature) == name


def test_score_and_saved_client_give_the_same_reasons(folder, tmp_path):
    app = create_app(folder, tmp_path / "clients.db").test_client()

    scored = app.post("/api/predict", json=applicant(**{"Credit Score": None})).get_json()
    person = {"name": "Test Person", "answers": applicant(**{"Credit Score": None})}
    saved = app.post("/api/clients", json=person).get_json()
    again = app.get(f"/api/clients/{saved['id']}/reasons").get_json()

    assert "reasons" not in saved
    assert again == scored
    assert scored["reasons"][0]["name"] in NUMERIC + CATEGORICAL


def test_model_without_reasons_still_scores(models, tmp_path):  # noqa: F811
    app = create_app(models, tmp_path / "clients.db").test_client()

    reply = app.post("/api/predict", json=applicant()).get_json()

    assert reply["reasons"] is None
    assert "probability" in reply


def test_reasons_for_a_client_that_cannot_be_explained(folder, tmp_path):
    database = tmp_path / "clients.db"
    app = create_app(folder, database).test_client()
    number = app.post("/api/clients", json={"name": "Test Person", "answers": applicant()}).get_json()["id"]
    # A retrained model that no longer offers the saved choice.
    saved = joblib.load(folder / "model.joblib")
    saved["eda"]["categories"] = dict.fromkeys(CATEGORICAL, ["z"])
    joblib.dump(saved, tmp_path / "model.joblib")
    retrained = create_app(tmp_path, database).test_client()

    assert retrained.get(f"/api/clients/{number}/reasons").status_code == 409
    assert app.get("/api/clients/999/reasons").status_code == 404
    assert create_app(tmp_path / "none", database).test_client().get(
        f"/api/clients/{number}/reasons").status_code == 503
