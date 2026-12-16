"""Compare the models, keep the best one and score it once on the holdout.

python train.py                      writes models/model.joblib and models/metrics.json
python train.py --install-schedule   retrain monthly with a Windows scheduled task (off by default)
python train.py --remove-schedule    delete that task
"""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import confusion_matrix, roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold

from loan.data import CSV, ROOT, clean, load, summarise
from loan.model import SEED, models, pipeline, split

MODEL_DIR = ROOT / "models"
FOLDS = 5
RESAMPLES = 500
TASK = "LoanModelRetraining"
LIBRARIES = ["imbalanced-learn", "numpy", "pandas", "scikit-learn", "xgboost"]


def build(name: str, smote: bool):
    """SMOTE pushes probabilities up, so a SMOTE model is recalibrated on rows it was not fitted on."""
    steps = pipeline(models()[name], smote)
    return CalibratedClassifierCV(steps, cv=FOLDS) if smote else steps


def out_of_fold(estimator, X: pd.DataFrame, y: pd.Series) -> tuple[np.ndarray, list[float]]:
    """A prediction for every training row from a model that did not see it, and AUC per fold."""
    predicted = np.zeros(len(y))
    scores = []
    for seen, unseen in StratifiedKFold(FOLDS, shuffle=True, random_state=SEED).split(X, y):
        fitted = clone(estimator).fit(X.iloc[seen], y.iloc[seen])
        predicted[unseen] = fitted.predict_proba(X.iloc[unseen])[:, 1]
        scores.append(float(roc_auc_score(y.iloc[unseen], predicted[unseen])))
    return predicted, scores


def best_threshold(y: pd.Series, p: np.ndarray) -> float:
    """Where the share of charge-offs caught minus the share of good loans flagged is largest."""
    fpr, tpr, thresholds = roc_curve(y, p)
    # The first cut-off is infinity ("flag nobody"), which JSON cannot hold.
    return float(thresholds[1 + np.argmax((tpr - fpr)[1:])])


def curve(y: pd.Series, p: np.ndarray) -> list[list[float]]:
    fpr, tpr, _ = roc_curve(y, p)
    grid = np.linspace(0, 1, 101)
    return [[round(float(x), 2), round(float(v), 4)] for x, v in zip(grid, np.interp(grid, fpr, tpr))]


def calibration(y: pd.Series, p: np.ndarray) -> list[dict]:
    """Mean predicted chance against the share charged off, in ten equal groups from low to high."""
    actual = y.to_numpy()
    return [{"loans": len(g), "predicted": round(float(p[g].mean()), 4), "observed": round(float(actual[g].mean()), 4)}
            for g in np.array_split(np.argsort(p, kind="stable"), 10)]


def precision_recall(actual: np.ndarray, flagged: np.ndarray) -> tuple[float, float]:
    caught = int((actual & flagged).sum())
    return caught / max(int(flagged.sum()), 1), caught / max(int(actual.sum()), 1)


def interval(values: list[float]) -> list[float]:
    return [round(float(v), 4) for v in np.percentile(values, [2.5, 97.5])]


def evaluate(y: pd.Series, p: np.ndarray, threshold: float) -> dict:
    flagged = p >= threshold
    tn, fp, fn, tp = (int(v) for v in confusion_matrix(y, flagged, labels=[0, 1]).ravel())
    actual = y.to_numpy().astype(bool)
    precision, recall = precision_recall(actual, flagged)
    rng = np.random.default_rng(SEED)
    draws = [rng.integers(0, len(actual), len(actual)) for _ in range(RESAMPLES)]
    resampled = [precision_recall(actual[i], flagged[i]) for i in draws]
    return {
        "loans": len(y),
        "roc_auc": round(float(roc_auc_score(y, p)), 4),
        "roc_auc_95": interval([roc_auc_score(actual[i], p[i]) for i in draws]),
        "precision": round(precision, 4),
        "precision_95": interval([r[0] for r in resampled]),
        "recall": round(recall, 4),
        "recall_95": interval([r[1] for r in resampled]),
        "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }


def train(df: pd.DataFrame) -> tuple[object, dict]:
    X_train, X_test, y_train, y_test = split(df)
    results = [{"name": name} for name in models()]
    predictions, scored = {}, {}
    # Each variant is compared as it would be saved. Plain ones come first, so a tie goes to one of them.
    for smote in (False, True):
        for result in results:
            name = result["name"]
            predicted, scores = out_of_fold(build(name, smote), X_train, y_train)
            predictions[name, smote] = predicted
            scored[name, smote] = round(float(np.mean(scores)), 4)
            summary = {"cv_auc": scored[name, smote], "cv_std": round(float(np.std(scores)), 4)}
            if smote:
                result["smote"] = summary
            else:
                result |= summary | {"roc": curve(y_train, predicted)}
            print(f"{name:22s} {'with' if smote else 'without':7s} SMOTE  "
                  f"cross-validated AUC {np.mean(scores):.4f} +/- {np.std(scores):.4f}", flush=True)

    # Model and threshold are chosen on training rows only; the holdout is scored afterwards.
    baseline = results[0]["name"]
    chosen, smote = max(scored, key=scored.get)
    predicted = predictions[chosen, smote]
    if smote:
        next(r for r in results if r["name"] == chosen)["roc"] = curve(y_train, predicted)
    threshold = round(best_threshold(y_train, predicted), 4)
    flagged = predicted >= threshold
    fitted = build(chosen, smote).fit(X_train, y_train)
    plain = build(baseline, False).fit(X_train, y_train)
    recorded = models() | {"SMOTE": pipeline(models()[baseline], True).named_steps["balance"],
                           "Calibration after SMOTE": build(baseline, True)}
    metrics = {
        "trained": datetime.now().isoformat(timespec="seconds"),
        "seed": SEED,
        "versions": {"python": platform.python_version(), **{n: version(n) for n in LIBRARIES}},
        "parameters": {n: {k: str(v) for k, v in e.get_params(deep=False).items() if v is not None and k != "estimator"}
                       for n, e in recorded.items()},
        "training_loans": len(y_train),
        "charged_off": round(float(y_train.mean()), 4),
        "models": results,
        "chosen": chosen,
        "chosen_smote": smote,
        "threshold": threshold,
        "threshold_point": [round(float(flagged[y_train == 0].mean()), 4),
                            round(float(flagged[y_train == 1].mean()), 4)],
        "calibration": calibration(y_train, predicted),
        "holdout": evaluate(y_test, fitted.predict_proba(X_test)[:, 1], threshold),
        "baseline": baseline,
        "baseline_holdout_auc": round(float(roc_auc_score(y_test, plain.predict_proba(X_test)[:, 1])), 4),
    }
    return fitted, metrics


def save(model: object, metrics: dict, eda: dict, folder: Path = MODEL_DIR) -> None:
    """The app reads one file, swapped in whole, so it never mixes two runs. metrics.json is a readable copy."""
    report = json.dumps(metrics, indent=1, allow_nan=False)  # the browser rejects NaN and Infinity
    folder.mkdir(exist_ok=True)
    bundle = {"model": model, "threshold": metrics["threshold"], "metrics": metrics, "eda": eda}
    joblib.dump(bundle, folder / "model.joblib.tmp")
    (folder / "metrics.json.tmp").write_text(report, encoding="utf-8")
    os.replace(folder / "model.joblib.tmp", folder / "model.joblib")
    os.replace(folder / "metrics.json.tmp", folder / "metrics.json")


def schedule(install: bool) -> None:
    """Create or delete the monthly Windows task. It runs this file with this Python."""
    command = ["schtasks", "/Delete", "/TN", TASK, "/F"]
    if install:
        run = f'"{sys.executable}" "{Path(__file__).resolve()}"'
        command = ["schtasks", "/Create", "/TN", TASK, "/TR", run, "/SC", "MONTHLY", "/ST", "09:00", "/F"]
    subprocess.run(command, check=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--install-schedule", action="store_true", help="retrain monthly (Windows)")
    group.add_argument("--remove-schedule", action="store_true", help="stop retraining monthly")
    args = parser.parse_args(argv)
    if args.install_schedule or args.remove_schedule:
        schedule(args.install_schedule)
        return

    df, counts = clean(load())
    model, metrics = train(df)
    metrics["data_sha256"] = hashlib.sha256(CSV.read_bytes()).hexdigest()
    save(model, metrics, summarise(df, counts))
    h = metrics["holdout"]
    print(f"\nchosen: {metrics['chosen']}, SMOTE {metrics['chosen_smote']}, threshold {metrics['threshold']}")
    print(f"holdout ({h['loans']} loans): AUC {h['roc_auc']} (95% {h['roc_auc_95']})")
    print(f"precision {h['precision']} (95% {h['precision_95']}), recall {h['recall']} (95% {h['recall_95']})")
    print(h["confusion"])
    print(f"largest calibration gap {max(abs(g['predicted'] - g['observed']) for g in metrics['calibration']):.4f}")
    print(f"baseline {metrics['baseline']} holdout AUC {metrics['baseline_holdout_auc']}")


if __name__ == "__main__":
    main()
