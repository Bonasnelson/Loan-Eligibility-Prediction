"""API checks with a small model on made-up rows."""
import json

import joblib
import pytest
from sklearn.linear_model import LogisticRegression

from app import NUMBERS, create_app
from loan.data import TARGET
from loan.model import CATEGORICAL, NUMERIC, pipeline
from tests.test_model import table


@pytest.fixture(scope="module")
def models(tmp_path_factory):
    folder = tmp_path_factory.mktemp("models")
    df = table()
    model = pipeline(LogisticRegression()).fit(df[NUMERIC + CATEGORICAL], df[TARGET])
    eda = {"categories": dict.fromkeys(CATEGORICAL, ["x", "y"]), "steps": {"raw": 2, "after": 1}}
    joblib.dump({"model": model, "threshold": 0.3, "metrics": {}, "eda": eda}, folder / "model.joblib")
    return folder


@pytest.fixture(scope="module")
def client(models):
    return create_app(models, models / "clients.db").test_client()


def applicant(**changes):
    values = {name: (low + high) // 2 for name, (_, low, high, _, _) in NUMBERS.items()}
    return values | dict.fromkeys(CATEGORICAL, "x") | changes


@pytest.mark.parametrize("path, own", [
    ("/", "ladder"), ("/data", "factors"), ("/models", "roc"), ("/score", "form"), ("/clients", "client-form"),
])
def test_each_page_holds_only_its_own_part(client, path, own):
    html = client.get(path).get_data(as_text=True)

    assert f'id="{own}"' in html
    assert html.count("<h1") == 1
    for tag in ("section", "div", "form"):
        assert html.count(f"<{tag}") == html.count(f"</{tag}>")
    assert f'href="{path}" aria-current="page"' in html
    others = {"ladder", "factors", "roc", "form", "client-form"} - {own}
    assert not [other for other in others if f'id="{other}"' in html]


def test_valid_applicant_gets_probability_and_decision(client):
    reply = client.post("/api/predict", json=applicant()).get_json()

    assert 0 <= reply["probability"] <= 1
    assert reply["higher_risk"] == (reply["probability"] >= 0.3)


def test_report_keeps_the_cleaning_steps_in_order(client):
    assert list(client.get("/api/report").get_json()["eda"]["steps"]) == ["raw", "after"]


def test_optional_fields_may_be_blank(client):
    blank = applicant(**{"Credit Score": None, "Annual Income": "", "Years in current job": None})

    assert client.post("/api/predict", json=blank).status_code == 200


@pytest.mark.parametrize("field, value", [
    ("Current Loan Amount", None),
    ("Current Loan Amount", 0),
    ("Credit Score", 7200),
    ("Monthly Debt", "1000"),
    ("Monthly Debt", True),
    ("Monthly Debt", float("nan")),
    ("Term", "forever"),
    ("Surprise", 1),
])
def test_bad_value_is_named(client, field, value):
    reply = client.post("/api/predict", data=json.dumps(applicant(**{field: value})),
                        content_type="application/json")

    assert reply.status_code == 400
    assert field in reply.get_json()["errors"]


@pytest.mark.parametrize("body", ["[1]", "not json", "[" * 4999 + "]" * 4999])
def test_body_must_be_a_json_object(client, body):
    assert client.post("/api/predict", data=body, content_type="application/json").status_code == 400


def test_other_hosts_and_large_bodies_are_refused(client):
    assert client.get("/api/report", headers={"Host": "evil.example"}).status_code == 400
    assert client.post("/api/predict", data="x" * 20_000,
                       content_type="application/json").status_code in (400, 413)


def test_without_a_model_the_page_is_told_what_to_run(tmp_path):
    reply = create_app(tmp_path).test_client().get("/api/report")

    assert reply.status_code == 503
    assert "train.py" in reply.get_json()["message"]
