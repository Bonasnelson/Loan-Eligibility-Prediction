"""Local web app.  python app.py  then open http://127.0.0.1:5000"""
import re
import unicodedata
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

import joblib
from flask import Flask, jsonify, render_template, request

from loan import clients, explain, files
from loan.data import LIMITS, ROOT
from loan.model import CATEGORICAL, NUMERIC, frame

# name: (label, smallest, largest, may be left blank, hint)
NUMBERS = {
    "Current Loan Amount": ("Loan amount", 1, 1_000_000, False, ""),
    "Credit Score": ("Credit score", 300, 850, True, "Loans in the data run from about 585 to 750"),
    "Annual Income": ("Annual income", 0, LIMITS["Annual Income"], True, ""),
    "Monthly Debt": ("Monthly debt payments", 0, LIMITS["Monthly Debt"], False, ""),
    "Years of Credit History": ("Years of credit history", 0, 80, False, ""),
    "Months since last delinquent": ("Months since a missed payment", 0, 200, True, "Blank if never"),
    "Number of Open Accounts": ("Open accounts", 0, 100, False, ""),
    "Number of Credit Problems": ("Credit problems", 0, 50, False, ""),
    "Current Credit Balance": ("Current credit balance", 0, LIMITS["Current Credit Balance"], False, ""),
    "Maximum Open Credit": ("Highest credit limit", 0, LIMITS["Maximum Open Credit"], False, ""),
    "Bankruptcies": ("Bankruptcies", 0, 20, True, ""),
    "Tax Liens": ("Tax liens", 0, 20, True, ""),
}
CHOICES = {
    "Term": ("Term", False),
    "Years in current job": ("Time in current job", True),
    "Home Ownership": ("Home ownership", False),
    "Purpose": ("Purpose", False),
}
# client's detail: (longest, pattern it must match, what to say when it does not)
CONTACT = {
    "name": (100, r".+", "Enter a name of up to 100 characters"),
    "phone": (30, r"(?=.*\d)[\d +().-]+", "Use digits, spaces and + ( ) . - only, up to 30 characters"),
    "email": (254, r"[^\s@]+@[^\s@]+", "Enter an email address such as name@example.com"),
}
LARGEST_ID = 2**63 - 1  # the largest number SQLite holds
# check()'s messages, reworded for a results file
IN_A_FILE = {"Required": "Missing", "Choose one of the listed options": "Not a known value"}
# page: (address, name in the top bar), in the bar's order
PAGES = {
    "overview": ("/", "Overview"),
    "data": ("/data", "Data"),
    "models": ("/models", "Models"),
    "score": ("/score", "Score"),
    "clients": ("/clients", "Clients"),
}


def form_fields(categories: dict) -> list[dict]:
    """The one description of the form: the page draws it and the server checks against it."""
    fields = [{"name": n, "label": CHOICES[n][0], "optional": CHOICES[n][1],
               "choices": categories[n]} for n in CATEGORICAL]
    for name in NUMERIC:
        label, low, high, optional, hint = NUMBERS[name]
        fields.append({"name": name, "label": label, "optional": optional,
                       "min": low, "max": high, "hint": hint})
    return fields


def check(values: dict, fields: list[dict]) -> tuple[dict, dict]:
    """Cleaned row and a message for each bad field."""
    row, errors = {}, {}
    for field in fields:
        name, value = field["name"], values.get(field["name"])
        if value is None or value == "":
            row[name] = None
            if not field["optional"]:
                errors[name] = "Required"
        elif "choices" in field:
            row[name] = value
            if value not in field["choices"]:
                errors[name] = "Choose one of the listed options"
        # bool is a kind of int in Python; NaN and infinity fail the range test.
        elif type(value) not in (int, float) or not field["min"] <= value <= field["max"]:
            errors[name] = f"Enter a number from {field['min']:,} to {field['max']:,}"
        else:
            row[name] = float(value)
    for name in set(values) - {f["name"] for f in fields}:
        errors[name] = "Unknown field"
    return row, errors

def check_contact(values: dict) -> tuple[dict, dict]:
    """Like check(), for a client's name, phone and email. Only the name is required."""
    row, errors = {}, {}
    for name, (longest, pattern, message) in CONTACT.items():
        value = values.get(name)
        value = "" if value is None else value
        if isinstance(value, str):
            value = value.strip()
        if value == "":
            row[name] = ""
            if name == "name":
                errors[name] = "Required"
        # Control characters, and half characters that cannot be stored, are refused.
        elif (not isinstance(value, str) or len(value) > longest
              or any(unicodedata.category(c) in ("Cc", "Cs") for c in value)
              or not re.fullmatch(pattern, value, re.ASCII)):
            errors[name] = message
        else:
            row[name] = value
    return row, errors


def sent_object() -> dict | None:
    """The body as a JSON object. Anything not sent as JSON is refused, so other sites cannot post here."""
    try:
        values = request.get_json(silent=True)
    except RecursionError:  # thousands of nested brackets; silent=True does not cover it
        return None
    return values if isinstance(values, dict) else None


def create_app(folder: Path = ROOT / "models", database: Path = ROOT / "instance" / "clients.db") -> Flask:
    app = Flask(__name__, static_folder=str(ROOT / "web"), static_url_path="")
    app.config.update(MAX_CONTENT_LENGTH=10_000, TRUSTED_HOSTS=["127.0.0.1", "localhost"])
    app.json.sort_keys = False  # the cleaning steps must stay in order
    try:
        # Only ever the file train.py wrote: loading a pickle from elsewhere can run code.
        saved = joblib.load(folder / "model.joblib")
        metrics, eda = saved["metrics"], saved["eda"]
        fields = form_fields(eda["categories"])
    except Exception:
        app.logger.exception("Could not load the model files in %s", folder)
        saved = None

    not_ready = ({"message": "No model yet. Run python train.py"}, 503)
    not_an_object = ({"message": "Send the form as a JSON object"}, 400)
    gone = ({"message": "That client is no longer saved"}, 404)

    def chances(rows: list[dict]) -> list[float]:
        return saved["model"].predict_proba(frame(rows))[:, 1].tolist()

    def score(row: dict) -> dict:
        probability = chances([row])[0]
        return {"probability": probability, "threshold": saved["threshold"],
                "higher_risk": probability >= saved["threshold"]}

    def explained(row: dict) -> dict:
        return score(row) | {"reasons": explain.reasons(saved["model"], row)}

    def save(client_id: int | None = None):
        """Add a client, or change one. The score is always worked out here, never taken from the page."""
        if saved is None:
            return not_ready
        values = sent_object()
        if values is None:
            return not_an_object
        contact, errors = check_contact(values)
        answers = values.get("answers")
        loan, loan_errors = check(answers if isinstance(answers, dict) else {}, fields)
        unknown = dict.fromkeys(set(values) - {*CONTACT, "answers"}, "Unknown field")
        errors = errors | loan_errors | unknown
        if errors:
            return {"message": "Check the marked fields", "errors": errors}, 400
        record = contact | {"answers": loan} | score(loan)
        record["scored_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if client_id is None:
            return {"id": clients.add(database, record)} | record, 201
        if not clients.update(database, client_id, record):
            return gone
        return {"id": client_id} | record

    for page, (path, _) in PAGES.items():
        app.add_url_rule(path, page, partial(render_template, f"{page}.html", page=page, pages=PAGES))
    # Part of Score, reached from there: the top bar has no room for a sixth link on a phone.
    app.add_url_rule("/score/file", "score_file",
                     partial(render_template, "score-file.html", page="score", pages=PAGES))

    @app.get("/api/report")
    def report():
        if saved is None:
            return not_ready
        return jsonify(metrics=metrics, eda=eda, fields=fields)

    @app.post("/api/predict")
    def predict():
        if saved is None:
            return not_ready
        values = sent_object()
        if values is None:
            return not_an_object
        row, errors = check(values, fields)
        if errors:
            return {"message": "Check the marked fields", "errors": errors}, 400
        return explained(row)

    @app.post("/api/score-file")
    def score_upload():
        if saved is None:
            return not_ready
        # Another site cannot send this type without the browser asking first, and the app never agrees.
        if request.mimetype != "text/csv":
            return {"message": "Send the file as text/csv"}, 415
        request.max_content_length = files.MAX_BYTES
        if (request.content_length or 0) > files.MAX_BYTES:
            return {"message": "The file is larger than 5 MB"}, 413
        try:
            applicants = files.read(request.get_data(cache=False))
        except ValueError as error:
            return {"message": str(error)}, 400

        labels = {field["name"]: field["label"] for field in fields}
        results, accepted, rows = [], [], []
        for number, loan_id, answers in applicants:
            result = {"row": number, "loan_id": loan_id, "reason": "The number of values does not match the header"}
            if answers is not None:
                row, errors = check(answers, fields)
                # A blank loan amount may have been the placeholder, which tidy() removes.
                if errors.get("Current Loan Amount") == "Required":
                    errors["Current Loan Amount"] = "Missing, or the placeholder 99999999"
                result["reason"] = "; ".join(
                    f"{labels[name]}: {IN_A_FILE.get(message, message)}" for name, message in errors.items())
                if not errors:
                    accepted.append(result)
                    rows.append(row)
            results.append(result)
        for result, probability in zip(accepted, chances(rows) if rows else []):
            result["probability"] = probability

        refused = [{"row": r["row"], "reason": r["reason"]} for r in results if r["reason"]]
        return {"rows": len(results), "scored": len(accepted),
                "higher_risk": sum(r["probability"] >= saved["threshold"] for r in accepted),
                "problems": refused[:20], "csv": files.write(results, saved["threshold"])}

    @app.get("/api/clients")
    def list_clients():
        return {"clients": clients.every(database)}

    @app.post("/api/clients")
    def add_client():
        return save()

    @app.put(f"/api/clients/<int(max={LARGEST_ID}):client_id>")
    def change_client(client_id):
        return save(client_id)

    @app.delete(f"/api/clients/<int(max={LARGEST_ID}):client_id>")
    def remove_client(client_id):
        return {} if clients.delete(database, client_id) else gone

    @app.get(f"/api/clients/<int(max={LARGEST_ID}):client_id>/reasons")
    def client_reasons(client_id):
        if saved is None:
            return not_ready
        client = next((c for c in clients.every(database) if c["id"] == client_id), None)
        if client is None:
            return gone
        # Checked again: retraining may have dropped a choice this client was saved with.
        row, errors = check(client["answers"], fields)
        if errors:
            return {"message": "Some saved answers are no longer offered. Edit this client and save again"}, 409
        return explained(row)

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
