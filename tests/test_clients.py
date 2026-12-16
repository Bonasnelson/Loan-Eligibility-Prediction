"""Client records, on a temporary database with made-up people."""
import json

import pandas as pd
import pytest

from app import create_app
from sample_clients import add_samples
from tests.test_app import applicant, models  # noqa: F401  (models is a fixture)


@pytest.fixture
def database(tmp_path):
    return tmp_path / "instance" / "clients.db"


@pytest.fixture
def app(models, database):  # noqa: F811
    """The same small model, with an empty database of its own."""
    return create_app(models, database).test_client()


def person(**changes):
    return {"name": "Test Person", "phone": "+1 555 0100", "email": "test@example.com",
            "answers": applicant()} | changes


def listed(app):
    return app.get("/api/clients").get_json()["clients"]


def test_saved_client_is_listed_with_a_score_and_survives_a_restart(app, models, database):  # noqa: F811
    reply = app.post("/api/clients", json=person(name="  Test Person  "))

    assert reply.status_code == 201
    [saved] = listed(app)
    assert saved["name"] == "Test Person"
    assert saved["higher_risk"] == (saved["probability"] >= saved["threshold"])
    assert saved["answers"]["Term"] == "x"
    assert listed(create_app(models, database).test_client()) == [saved]


def test_client_can_be_changed_and_deleted(app):
    number = app.post("/api/clients", json=person()).get_json()["id"]
    app.post("/api/clients", json=person(name="another person", phone="", email=None))

    assert app.put(f"/api/clients/{number}", json=person(name="New Name")).status_code == 200
    assert [c["name"] for c in listed(app)] == ["another person", "New Name"]
    assert app.delete(f"/api/clients/{number}").status_code == 200
    assert [c["name"] for c in listed(app)] == ["another person"]


def test_accented_names_sort_with_their_letter(app):
    for name in ["Zed", "\u00c9mile", "adam"]:
        app.post("/api/clients", json=person(name=name))

    assert [c["name"] for c in listed(app)] == ["adam", "\u00c9mile", "Zed"]


def test_missing_client_is_said_so_and_its_number_is_not_reused(app):
    number = app.post("/api/clients", json=person()).get_json()["id"]
    app.delete(f"/api/clients/{number}")

    assert app.put(f"/api/clients/{number}", json=person()).status_code == 404
    assert app.delete(f"/api/clients/{number}").status_code == 404
    # Too large for the database: refused by the route (405, as the static files also match the path).
    assert app.delete(f"/api/clients/{2**64}").status_code == 405
    assert app.post("/api/clients", json=person()).get_json()["id"] > number
    assert len(listed(app)) == 1


@pytest.mark.parametrize("field, value", [
    ("name", ""),
    ("name", "   "),
    ("name", None),
    ("name", 7),
    ("name", "x" * 101),
    ("name", "two\nlines"),
    ("name", "\ud800"),
    ("phone", "call me"),
    ("phone", "---"),
    ("email", "nobody"),
    ("email", "a b@example.com"),
    ("score", 0),
])
def test_bad_detail_is_named_and_nothing_is_saved(app, field, value):
    reply = app.post("/api/clients", data=json.dumps(person(**{field: value})), content_type="application/json")

    assert reply.status_code == 400
    assert field in reply.get_json()["errors"]
    assert listed(app) == []


def test_loan_answers_are_checked_like_a_single_score(app):
    reply = app.post("/api/clients", json=person(answers=applicant(**{"Term": "forever"})))

    assert "Term" in reply.get_json()["errors"]
    assert "Term" in app.post("/api/clients", json=person(answers="x")).get_json()["errors"]
    assert listed(app) == []


def test_only_json_is_accepted(app):
    """A form on another website can only send other types, so it cannot add a client."""
    reply = app.post("/api/clients", data=json.dumps(person()), content_type="text/plain")

    assert reply.status_code == 400
    assert listed(app) == []


def test_text_is_stored_as_text(app):
    name = "Robert'); DROP TABLE clients;-- <b>"
    app.post("/api/clients", json=person(name=name))

    assert [c["name"] for c in listed(app)] == [name]


def test_samples_fill_only_an_empty_list(app):
    rows = pd.DataFrame([applicant(Bankruptcies=float("nan")), applicant(Term="forever"),
                         applicant(), applicant(), applicant()])

    assert add_samples(app, rows, wanted=3) == 3
    assert add_samples(app, rows, wanted=3) == 0
    assert [c["name"] for c in listed(app)] == ["Sample client 01", "Sample client 02", "Sample client 03"]
    assert listed(app)[0]["answers"]["Bankruptcies"] is None
