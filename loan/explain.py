"""Why a score: how far each answer moved the saved model's result. XGBoost without SMOTE only."""
from xgboost import DMatrix, XGBClassifier

from loan.model import CATEGORICAL, NUMERIC, frame

TOP = 5


def question(feature: str) -> str:
    """The answer a model column came from: "categorical__Purpose_other" is "Purpose"."""
    name = feature.split("__", 1)[1].removeprefix("missingindicator_")
    return next(c for c in NUMERIC + CATEGORICAL if name == c or name.startswith(f"{c}_"))


def contributions(model, row: dict) -> tuple[dict[str, float], float] | None:
    """(effect of each answer, starting point) in log-odds, which add up to the score."""
    steps = getattr(model, "named_steps", {})  # a SMOTE model is a calibrating wrapper, with no steps
    estimator = steps.get("model")
    if not isinstance(estimator, XGBClassifier):
        return None
    prepare = steps["prepare"]
    inputs = DMatrix(prepare.transform(frame([row])))
    *parts, start = estimator.get_booster().predict(inputs, pred_contribs=True)[0].tolist()
    effects = dict.fromkeys(NUMERIC + CATEGORICAL, 0.0)
    for feature, part in zip(prepare.get_feature_names_out(), parts, strict=True):
        effects[question(feature)] += part
    return effects, start


def reasons(model, row: dict) -> list[dict] | None:
    """The answers that moved the score most, largest first. None for another kind of model."""
    found = contributions(model, row)
    if found is None:
        return None
    effects = found[0]
    largest = sorted(effects, key=lambda name: abs(effects[name]), reverse=True)[:TOP]
    return [{"name": name, "value": row[name], "effect": effects[name]} for name in largest if effects[name]]
