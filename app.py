"""Local web app.  python app.py  then open http://127.0.0.1:5000"""
from pathlib import Path

import joblib
import pandas as pd
from flask import Flask, jsonify, request

from loan.data import LIMITS, ROOT
from loan.model import CATEGORICAL, NUMERIC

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


def create_app(folder: Path = ROOT / "models") -> Flask:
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

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/report")
    def report():
        if saved is None:
            return not_ready
        return jsonify(metrics=metrics, eda=eda, fields=fields)

    @app.post("/api/predict")
    def predict():
        if saved is None:
            return not_ready
        try:
            values = request.get_json(silent=True)
        except RecursionError:  # thousands of nested brackets; silent=True does not cover it
            values = None
        if not isinstance(values, dict):
            return {"message": "Send the form as a JSON object"}, 400
        row, errors = check(values, fields)
        if errors:
            return {"message": "Check the marked fields", "errors": errors}, 400
        frame = pd.DataFrame([row], columns=NUMERIC + CATEGORICAL).astype(dict.fromkeys(NUMERIC, float))
        probability = float(saved["model"].predict_proba(frame)[0, 1])
        return {"probability": probability, "threshold": saved["threshold"],
                "higher_risk": probability >= saved["threshold"]}

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
