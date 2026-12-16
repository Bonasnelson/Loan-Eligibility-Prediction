"""Scoring a whole file, with made-up rows."""
import csv
import io

import pytest

from app import create_app
from loan import files
from tests.test_app import applicant, client, models  # noqa: F401  (client and models are fixtures)


def sheet(*rows, header=None):
    header = header or ["Loan ID", *applicant()]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows([row.get(name, "") for name in header] if isinstance(row, dict) else row for row in rows)
    return out.getvalue().encode()


def upload(client, body, kind="text/csv"):  # noqa: F811
    return client.post("/api/score-file", data=body, content_type=kind)


def results(reply):
    return list(csv.DictReader(io.StringIO(reply.get_json()["csv"])))


def test_each_row_gets_a_score_or_a_reason_in_file_order(client):  # noqa: F811
    good = applicant(**{"Loan ID": "abc-123"})
    body = sheet(good, {}, applicant(**{"Current Loan Amount": 99999999}), applicant(Term="forever"),
                 applicant(**{"Monthly Debt": "lots"}), ["too", "short"], good)

    reply = upload(client, b"\xef\xbb\xbf" + body)
    lines = results(reply)

    assert reply.status_code == 200
    assert [line["Row"] for line in lines] == ["2", "4", "5", "6", "7", "8"]  # the blank row 3 is skipped
    assert [bool(line["Chance of charge-off (%)"]) for line in lines] == [True, False, False, False, False, True]
    assert lines[0]["Loan ID"] == "abc-123"
    assert lines[1]["Why not scored"] == "Loan amount: Missing, or the placeholder 99999999"
    assert lines[2]["Why not scored"] == "Term: Not a known value"
    assert lines[3]["Why not scored"].startswith("Monthly debt payments: Enter a number")
    assert lines[4]["Why not scored"] == "The number of values does not match the header"
    summary = reply.get_json()
    assert (summary["rows"], summary["scored"]) == (6, 2)
    assert [problem["row"] for problem in summary["problems"]] == [4, 5, 6, 7]


def test_a_file_row_scores_the_same_as_the_form(client):  # noqa: F811
    # Written the ways the training data writes them: score times ten, "n/a" for blank.
    row = applicant(**{"Credit Score": 7200, "Years in current job": "n/a", "Annual Income": ""})
    form = applicant(**{"Credit Score": 720, "Years in current job": None, "Annual Income": None})

    line = results(upload(client, sheet(row)))[0]
    expected = client.post("/api/predict", json=form).get_json()

    assert line["Chance of charge-off (%)"] == f"{expected['probability'] * 100:.2f}"
    assert line["Risk"] == ("Higher" if expected["higher_risk"] else "Lower")


@pytest.mark.parametrize("loan_id", ["=1+1", "+1", "-1", "@cmd", "x\ty", "a,=1", "x" * 65, "<b>"])
def test_only_a_plain_loan_id_is_copied_out(client, loan_id):  # noqa: F811
    lines = results(upload(client, sheet(applicant(**{"Loan ID": loan_id}))))

    assert lines[0]["Loan ID"] == ""


def test_nothing_else_typed_in_the_file_comes_back(client):  # noqa: F811
    hostile = "=HYPERLINK(1)"
    body = sheet(applicant(Term=hostile, Purpose=hostile, **{"Monthly Debt": hostile}))

    assert hostile not in upload(client, body).get_data(as_text=True)


@pytest.mark.parametrize("body, message", [
    (b"", "Columns missing"),
    (b"Term,Purpose\nx,x\n", "Columns missing"),
    (sheet(header=list(applicant())), "no applicants"),
    (sheet(header=[*applicant(), "Term"]), "Columns listed twice: Term"),
    (sheet(applicant()) + b'"unclosed', "could not be read"),
    ("Café".encode("latin-1"), "UTF-8"),
])
def test_a_file_that_cannot_be_used_says_why(client, body, message):  # noqa: F811
    reply = upload(client, body)

    assert reply.status_code == 400
    assert message in reply.get_json()["message"]


def test_too_many_rows_are_refused(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(files, "MAX_ROWS", 2)

    assert upload(client, sheet(applicant(), applicant())).status_code == 200
    reply = upload(client, sheet(applicant(), applicant(), applicant()))

    assert reply.status_code == 400
    assert "more than 2 rows" in reply.get_json()["message"]


def test_only_a_csv_of_limited_size_is_taken(client):  # noqa: F811
    body = sheet(applicant())

    for kind in ("multipart/form-data; boundary=x", "text/plain", "application/x-www-form-urlencoded", None):
        assert upload(client, body, kind).status_code == 415
    assert upload(client, body + b"\n" * files.MAX_BYTES).status_code == 413
    # Larger than the limit on every other route, which must not apply here.
    assert upload(client, body + b"\n" * 100_000).status_code == 200


def test_the_page_is_part_of_score(client):  # noqa: F811
    html = client.get("/score/file").get_data(as_text=True)

    assert 'id="file-form"' in html
    assert 'href="/score" aria-current="true"' in html
    assert 'href="/score/file"' in client.get("/score").get_data(as_text=True)


def test_a_chance_printed_like_the_threshold_gets_more_decimals():
    rows = [{"row": 2, "loan_id": "", "reason": "", "probability": p} for p in (0.29801, 0.29804, 0.5)]

    lines = list(csv.DictReader(io.StringIO(files.write(rows, 0.29804))))

    assert [(line["Chance of charge-off (%)"], line["Risk"]) for line in lines] == [
        ("29.8010", "Lower"), ("29.8040", "Higher"), ("50.00", "Higher")]


def test_without_a_model_nothing_is_scored(tmp_path):
    assert upload(create_app(tmp_path).test_client(), sheet(applicant())).status_code == 503
