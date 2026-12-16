"""Training run on made-up loans."""
import joblib
import numpy as np
import pytest
from imblearn.pipeline import Pipeline
from sklearn.calibration import CalibratedClassifierCV

import train as train_module

from loan.data import TARGET
from loan.model import NUMERIC, split
from tests.test_model import table
from train import TASK, best_threshold, build, main, save, train


@pytest.fixture(scope="module")
def run():
    df = table(600)
    rng = np.random.default_rng(1)
    df[NUMERIC[0]] = df[TARGET] * 20 + rng.normal(100, 10, len(df))  # something to learn
    X_train, X_test, _, _ = split(df)
    fitted_on = set()
    real_fit = Pipeline.fit

    def spy(self, X, y=None, **params):
        fitted_on.update(X.index)
        return real_fit(self, X, y, **params)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Pipeline, "fit", spy)
        model, metrics = train(df)
    return df, X_train, X_test, model, metrics, fitted_on


def test_nothing_is_fitted_on_the_holdout(run):
    _, X_train, X_test, _, _, fitted_on = run

    assert fitted_on == set(X_train.index)
    assert not fitted_on & set(X_test.index)


def test_report_is_consistent(run):
    _, _, X_test, _, metrics, _ = run

    assert len(metrics["models"]) == 4
    scores = {(m["name"], smote): (m["smote"] if smote else m)["cv_auc"]
              for m in metrics["models"] for smote in (False, True)}
    assert scores[metrics["chosen"], metrics["chosen_smote"]] == max(scores.values())
    assert 0 < metrics["threshold"] < 1
    holdout = metrics["holdout"]
    assert sum(holdout["confusion"].values()) == len(X_test) == holdout["loans"]
    for key in ("roc_auc", "precision", "recall"):
        low, high = holdout[f"{key}_95"]
        assert low <= holdout[key] <= high


def test_calibration_groups_cover_the_training_loans(run):
    df, X_train, _, _, metrics, _ = run
    groups = metrics["calibration"]

    assert len(groups) == 10 and sum(g["loans"] for g in groups) == len(X_train)
    assert [g["predicted"] for g in groups] == sorted(g["predicted"] for g in groups)
    observed = sum(g["loans"] * g["observed"] for g in groups) / len(X_train)
    assert observed == pytest.approx(df.loc[X_train.index, TARGET].mean(), abs=1e-3)


def test_retraining_summarises_the_data_it_trained_on(run, monkeypatch, tmp_path):
    df, _, _, model, metrics, _ = run
    counts = {"after outliers": len(df)}
    saved = []
    (tmp_path / "credit.csv").write_text("x", encoding="utf-8")
    monkeypatch.setattr(train_module, "CSV", tmp_path / "credit.csv")
    monkeypatch.setattr(train_module, "load", lambda: df)
    monkeypatch.setattr(train_module, "clean", lambda raw: (raw, counts))
    monkeypatch.setattr(train_module, "train", lambda frame: (model, dict(metrics)))
    monkeypatch.setattr(train_module, "save", lambda *args: saved.extend(args))

    main([])

    assert saved[2]["steps"] == counts
    assert saved[2]["categories"]["Term"] == sorted(df["Term"].unique())


def test_saved_model_predicts_the_same(run, tmp_path):
    _, _, X_test, model, metrics, _ = run

    save(model, metrics, {"steps": {}}, tmp_path)
    saved = joblib.load(tmp_path / "model.joblib")

    assert np.allclose(saved["model"].predict_proba(X_test), model.predict_proba(X_test))
    assert saved["threshold"] == metrics["threshold"]
    assert saved["metrics"] == metrics and saved["eda"] == {"steps": {}}
    assert not list(tmp_path.glob("*.tmp"))


def test_threshold_separates_clear_cases():
    y = np.array([0, 0, 0, 1, 1])

    assert best_threshold(y, np.array([0.1, 0.2, 0.3, 0.7, 0.9])) == 0.7


def test_threshold_is_a_number_when_the_model_has_no_signal():
    y = np.array([0, 1, 0, 1])

    assert np.isfinite(best_threshold(y, np.array([0.9, 0.1, 0.8, 0.2])))


def test_smote_model_keeps_probabilities_near_the_real_rate(run):
    df, X_train, X_test, _, _, _ = run
    y_train = df.loc[X_train.index, TARGET]

    predicted = build("Logistic regression", True).fit(X_train, y_train).predict_proba(X_test)[:, 1]

    assert len(predicted) == len(X_test)  # nothing is resampled when predicting
    assert predicted.mean() == pytest.approx(y_train.mean(), abs=0.05)


def test_a_winning_smote_model_is_calibrated_and_reported(run, monkeypatch):
    df = run[0]
    real = train_module.out_of_fold

    def favour_smote(estimator, X, y):
        predicted, scores = real(estimator, X, y)
        return predicted, [s + 1 for s in scores] if isinstance(estimator, CalibratedClassifierCV) else scores

    monkeypatch.setattr(train_module, "out_of_fold", favour_smote)
    model, metrics = train(df)

    assert metrics["chosen_smote"] is True
    assert isinstance(model, CalibratedClassifierCV)
    X_train = run[1]
    y_train = df.loc[X_train.index, TARGET]
    calibrated, _ = real(build(metrics["chosen"], True), X_train, y_train)
    assert metrics["threshold"] == round(best_threshold(y_train, calibrated), 4)  # set on what the app shows


@pytest.mark.parametrize("flag, action", [("--install-schedule", "/Create"), ("--remove-schedule", "/Delete")])
def test_schedule_options_only_touch_the_task(monkeypatch, flag, action):
    calls = []
    monkeypatch.setattr(train_module.subprocess, "run", lambda command, check: calls.append(command))
    monkeypatch.setattr(train_module, "load", lambda: pytest.fail("must not train"))

    main([flag])

    assert calls[0][:4] == ["schtasks", action, "/TN", TASK]
