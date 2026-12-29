"""Predictions API with small synthetic files and, where needed, a tiny model trained here.

No database, no network: psycopg.connect is refused and the service reads only a temporary folder.
"""
import hashlib
import importlib.util
import json
import sys

import psycopg
import pytest
from fastapi.exceptions import ResponseValidationError
from fastapi.testclient import TestClient

from backend.api.component_1 import routes
from backend.main import create_app
from backend.services.component_1 import predictions as page

API = "/api/v1/component-1/predictions"
HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None
needs_xgboost = pytest.mark.skipif(not HAS_XGBOOST, reason="xgboost is not installed")
A, B = "UC_synthetic_owned_A", "UC_synthetic_owned_B"
COLUMNS = ["duration_seconds", "publish_hour", "publish_weekday", "days_since_previous_upload", "is_first_in_data",
           "size_band_backfilled", "baseline_7", "n_prior_7", "baseline_14", "n_prior_14", "baseline_30", "n_prior_30",
           "duration_bucket_long", "duration_bucket_short", "category_id_24", "category_id_25", "size_band_large", "size_band_small"]
CHANNEL = {"channel_id": A, "channel_name": "Owned Channel A", "model": f"models/{A}.json", "training_videos": 60,
           "baselines": {"7": 3.0, "14": 3.1, "30": 3.2}, "n_prior": {"7": 50, "14": 45, "30": 30}, "size_band": "small",
           "typical_gap_days": 0.25, "longest_usual_gap_days": 2.0, "typical_length": 120, "usual_length": [30, 600],
           "typical_hour": 18, "videos_per_hour": [0] * 17 + [3, 40, 17, 0, 0, 0, 0],
           "categories": [{"category_id": "25", "name": "News & Politics", "videos": 60}],
           "suggestion_grid": {"lengths": [30, 60, 120, 300, 600], "gaps": [0.1, 0.25, 0.5, 1.0, 2.0]}}
C, D = "UC_synthetic_owned_C", "UC_synthetic_owned_D"
FEW = {**CHANNEL, "channel_id": C, "channel_name": "Owned Channel C", "model": f"models/{C}.json", "training_videos": 15}
NARROW = {**CHANNEL, "channel_id": D, "channel_name": "Owned Channel D", "model": f"models/{D}.json", "training_videos": 25,
          "usual_length": [30, 40], "videos_per_hour": [0, 0, 0, 25] + [0] * 20,  # short morning videos only
          "suggestion_grid": {"lengths": [30, 35, 40], "gaps": [0.1, 0.25]}}
REASON = {"reason": "length", "kind": "choice", "push": 0.5, "text": "A length of 2 min 0 s raised the estimate."}
VIDEO = {"video_id": "synthetic01", "channel_id": A, "published_at": "2026-12-01T10:00:00Z", "duration_seconds": 120,
         "probability": 0.7, "predicted_above": True, "confidence": "Medium", "above_baseline": True, "views_7_days": 2000,
         "usual_views_7_days": 999, "reasons": [REASON],
         "indicators": {"views_per_subscriber": 0.02, "views_per_day": 285.7, "likes_per_1000_views": 12.5, "comments_per_1000_views": None}}
RESULTS = {
    "freeze_id": "synthetic", "data_up_to": "2026-12-13",
    "summary": {"strategies": [{"strategy": "similarity_weighted", "test": 0.7, "cold_start": 0.6}],
                "comparisons": [{"evaluation": "test", "against": "channel_only", "difference": 0.1, "low": -0.1, "high": 0.3}],
                "test_period": {"first_day": "2026-11-30", "last_day": "2026-12-05", "videos": 2, "above_baseline": 1,
                                "channels": 2, "channels_in_metric": 1}},
    "classification": {"threshold": 0.43, "accuracy": 0.67, "balanced_accuracy": 0.64, "precision": 0.58, "recall": 0.5, "f1": 0.54,
                       "majority_accuracy": 0.62},
    "confidence_check": [{"level": level, "videos": 10, "correct": 7} for level in ("High", "Medium", "Low")],
    "indicators": [{"channel_id": A, "channel_name": "Owned Channel A", "videos": 50, **VIDEO["indicators"]}],
    "importance": [{"reason": "length", "label": "Video length", "value": 0.6}],
    "track_record": [{"low": i / 5, "high": (i + 1) / 5, "videos": 10 * (i + 1), "above_baseline": i} for i in range(5)],
    "channels": [{"channel_id": c, "channel_name": f"Owned Channel {c[-1]}", "test_videos": 1, "above_baseline": 1, "roc_auc": None}
                 for c in (A, B)],
    "videos": [VIDEO, {**VIDEO, "video_id": "synthetic02", "channel_id": B, "duration_seconds": None}],
}
PLAN = {"columns": COLUMNS, "channels": [CHANNEL, FEW, NARROW],
        "not_enough_history": [{"channel_id": B, "channel_name": "Owned Channel B", "training_videos": 3}]}
SLOT = {"duration_seconds": 180, "publish_weekday": 0, "publish_hour": 18, "category_id": "25", "category": "News & Politics",
        "probability": 0.8, "confidence": "Medium", "warnings": [], "reasons": [REASON]}
BEST = {"lengths": [180], "channels": [{"channel_id": A, "channel_name": "Owned Channel A", "plans_scored": 168,
                                        "days_since_previous_upload": 0.25, "inside": [SLOT],
                                        "outside": [{**SLOT, "publish_hour": 3, "confidence": "Low", "warnings": ["Never at this hour."]}]}]}
QUERY = {"channel_id": A, "duration_seconds": 120, "category_id": "25", "publish_weekday": 2, "publish_hour": 18}
HOLDOUT_API = "/api/v1/component-1/holdout"
UNSEEN = {"channel": 1, "videos": 30, "above_baseline": 12, "counted": True, "roc_auc": 0.6, "roc_auc_traditional_pooled": 0.55,
          "pr_auc": 0.5, "neighbour": "Owned Channel A", "similarity": 0.8}
HOLDOUT = {
    "export_id": "synthetic_export", "training_freeze": "synthetic", "run_git_commit": "0" * 40,
    "pre_registered": "docs/component_1_refinement_plan.md", "period": {"first_day": "2026-11-30", "last_day": "2026-12-05"},
    "profile_before": "2026-11-22", "channels_in_export": 3, "channels_scored": 2, "channels_in_metric": 1, "videos": 33,
    "above_baseline": 13, "threshold": 0.43, "resamples": 5000, "seed": 42,
    "primary": {"strategy": "similarity_weighted", "estimate": 0.6, "low": 0.45, "high": 0.75},
    "derana_test": {"estimate": 0.7, "channels": 2},
    "difference": {"against": "traditional_pooled", "estimate": 0.05, "low": -0.1, "high": 0.2},
    "rules": [{"rule": "generalizes", "label": "Generalizes", "criterion": "Lower end above 0.5", "met": False},
              {"rule": "similarity_helps", "label": "Similarity helps", "criterion": "Interval above 0", "met": False}],
    "strategies": [{"strategy": s, "mean_channel_roc_auc": 0.6, "roc_auc": 0.62, "pr_auc": 0.5}
                   for s in ("similarity_weighted", "traditional_pooled", "channel_only")],
    "classification": [{"model": "similarity_weighted", "predicted_positive_rate": 0.4, "accuracy": 0.6, "balanced_accuracy": 0.6,
                        "precision": 0.55, "recall": 0.5, "f1": 0.52},
                       {"model": "majority_class", "predicted_positive_rate": 0.0, "accuracy": 0.6, "balanced_accuracy": 0.5,
                        "precision": None, "recall": 0.0, "f1": 0.0}],
    "f1_all_positive": 0.56,
    "channels": [UNSEEN, {**UNSEEN, "channel": 2, "videos": 3, "above_baseline": 1, "counted": False, "roc_auc": None,
                          "roc_auc_traditional_pooled": None, "pr_auc": None}],
}
HOLDOUT_CHANNEL_FIELDS = set(UNSEEN)
RUN5_API = API + "/run5"
RUN5_METRICS = {"mean_channel_roc_auc": 0.7, "roc_auc": 0.72, "pr_auc": 0.6}
RUN5 = {
    "freeze_id": "synthetic", "run_git_commit": "5" * 40, "plan": "docs/component_1_run5_plan.md", "train_videos": 300,
    "test_videos": 60, "text_features": 20,
    "warnings": {"test_week_reused": "The test week is reused (made up).", "upload_day_text": "Upload-day text is assumed (made up)."},
    "primary": {"strategy": "similarity_weighted", "run5": 0.75, "run4": 0.7, "difference": 0.05, "low": 0.01, "high": 0.09,
                "channels": 2, "videos": 60, "resamples": 5000, "seed": 42, "met": True},
    "strategies": [{"strategy": s, "run5": {**RUN5_METRICS, "mean_channel_roc_auc": 0.75}, "run4": RUN5_METRICS}
                   for s in ("similarity_weighted", "channel_only", "traditional_pooled")],
    "comparisons": [{"against": "traditional_pooled", "difference": 0.02, "low": -0.05, "high": 0.1},
                    {"against": "channel_only", "difference": 0.1, "low": 0.03, "high": 0.2}],
    "shap": {"text_share": 0.4, "top": [{"feature": "title_chars", "label": "Title length (characters)", "text": True, "value": 0.3},
                                        {"feature": "baseline_7", "label": "Channel's usual views (7 days)", "text": False,
                                         "value": 0.2}]},
}


@pytest.fixture(autouse=True)
def no_real_connections(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("a test tried to open a real database connection")
    monkeypatch.setattr(psycopg, "connect", refuse)


def tiny_model(path):
    """Longer videos and evening hours do better."""
    import numpy as np
    import xgboost
    rng = np.random.default_rng(0)
    X = rng.uniform(0, 1, (400, len(COLUMNS)))
    X[:, 0] *= 1200
    X[:, 1] = rng.integers(0, 24, 400)
    y = (X[:, 0] / 1200 + (X[:, 1] >= 17) * 0.5 + rng.normal(0, 0.2, 400) > 0.8).astype(int)
    model = xgboost.train({"objective": "binary:logistic", "max_depth": 2, "nthread": 1, "seed": 0},
                          xgboost.DMatrix(X, y, feature_names=COLUMNS), 20)
    model.save_model(path)


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "models").mkdir()
    (tmp_path / "predictions.json").write_text(json.dumps(RESULTS), encoding="utf-8")
    (tmp_path / "plan.json").write_text(json.dumps(PLAN), encoding="utf-8")
    (tmp_path / "opportunities.json").write_text(json.dumps(BEST), encoding="utf-8")
    for channel in PLAN["channels"]:
        model = tmp_path / channel["model"]
        tiny_model(model) if HAS_XGBOOST else model.write_text("{}")
    names = ("predictions.json", "plan.json", "opportunities.json", *(c["model"] for c in PLAN["channels"]))
    (tmp_path / "manifest.json").write_text(json.dumps(
        {"files": {n: hashlib.sha256((tmp_path / n).read_bytes()).hexdigest() for n in names}}), encoding="utf-8")
    return tmp_path


def client_for(store):
    app = create_app()
    app.dependency_overrides[routes.predictions] = lambda: store
    return TestClient(app)


@pytest.fixture
def client(folder):
    return client_for(page.PredictionStore(folder))


@pytest.fixture
def holdout_folder(folder):
    """The same files plus holdout.json, with its checksum in the manifest."""
    (folder / "holdout.json").write_text(json.dumps(HOLDOUT), encoding="utf-8")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["holdout.json"] = hashlib.sha256((folder / "holdout.json").read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def add_file(folder, name, data):
    """Write one more exported file and its checksum into the manifest."""
    (folder / name).write_text(json.dumps(data), encoding="utf-8")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"][name] = hashlib.sha256((folder / name).read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


@pytest.fixture
def run5_folder(folder):
    """The same files plus run5.json, with its checksum in the manifest."""
    return add_file(folder, "run5.json", RUN5)


def test_overview_has_the_results_and_plan_options_but_no_videos_or_model_internals(client):
    body = client.get(API).json()
    assert body["summary"] == RESULTS["summary"] and body["track_record"] == RESULTS["track_record"]
    assert "videos" not in body
    assert all(body[name] == RESULTS[name] for name in ("classification", "confidence_check", "indicators"))
    channel = body["plan"]["channels"][0]
    assert channel["views_to_beat"] == 999 and channel["typical_gap_days"] == 0.25
    assert {"model", "baselines", "n_prior", "size_band", "suggestion_grid"}.isdisjoint(channel)
    assert body["plan"]["not_enough_history"] == PLAN["not_enough_history"]


def test_videos_of_one_channel_only(client):
    body = client.get(f"{API}/videos", params={"channel_id": A}).json()
    assert [v["video_id"] for v in body["videos"]] == ["synthetic01"]
    assert body["videos"][0]["reasons"] == [REASON]
    assert (body["videos"][0]["predicted_above"], body["videos"][0]["confidence"]) == (True, "Medium")
    assert body["videos"][0]["indicators"] == VIDEO["indicators"]
    missing = client.get(f"{API}/videos", params={"channel_id": "UCnobody"})
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"


def test_opportunities_of_one_channel(client):
    body = client.get(f"{API}/opportunities", params={"channel_id": A}).json()
    assert body == BEST["channels"][0]
    missing = client.get(f"{API}/opportunities", params={"channel_id": B})
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"


@needs_xgboost
def test_plan_class_and_confidence(client, folder):
    ask = lambda **changes: client.get(f"{API}/plan", params={**QUERY, **changes}).json()
    usual, odd = ask(), ask(publish_hour=3, duration_seconds=31)
    assert usual["confidence"] == "Medium" and usual["warnings"] == []  # 60 training videos, inside the usual range
    assert odd["confidence"] == "Low" and odd["warnings"]
    for body in (usual, odd, ask(duration_seconds=600)):
        assert body["predicted_above"] is (body["probability"] >= 0.43)
    assert {ask(duration_seconds=s)["predicted_above"] for s in (31, 600)} == {True, False}


@needs_xgboost
def test_plan_is_the_score_of_the_saved_model(client, folder):
    import numpy as np
    import xgboost
    body = client.get(f"{API}/plan", params=QUERY).json()
    row = [120, 18, 2, 0.25, 0, 0, 3.0, 50, 3.1, 45, 3.2, 30, 1, 0, 0, 1, 0, 1]  # the capped counts of earlier videos
    model = xgboost.Booster()
    model.load_model(folder / CHANNEL["model"])
    expected = float(model.predict(xgboost.DMatrix(np.array([row], dtype=float), feature_names=COLUMNS))[0])
    assert body["probability"] == pytest.approx(expected, abs=1e-4)
    assert body["views_to_beat"] == 999 and body["days_since_previous_upload"] == 0.25
    assert body["track_record"]["low"] <= body["probability"] < body["track_record"]["high"]
    assert body["reasons"] and all(r["text"].endswith(" the estimate.") for r in body["reasons"])
    sizes = [abs(r["push"]) for r in body["reasons"]]
    assert sizes == sorted(sizes, reverse=True) and len(sizes) <= page.TOP_PLAN
    assert body["warnings"] == []


@needs_xgboost
def test_choices_change_the_estimate_and_the_gap_is_used(client):
    ask = lambda **changes: client.get(f"{API}/plan", params={**QUERY, **changes}).json()
    assert ask(duration_seconds=590)["probability"] > ask(duration_seconds=70)["probability"]
    assert ask(publish_hour=18)["probability"] > ask(publish_hour=3)["probability"]
    assert ask(days_since_previous_upload=1.5)["days_since_previous_upload"] == 1.5


@needs_xgboost
def test_a_plan_below_the_threshold_gets_up_to_three_changes_inside_the_usual_range(client):
    ask = lambda **changes: client.get(f"{API}/plan", params={**QUERY, **changes}).json()
    body = ask(duration_seconds=31)
    assert body["predicted_above"] is False
    better = body["improvement"]
    assert better["status"] == "suggestions" and better["message"] == page.IMPROVE_MESSAGES["suggestions"]
    assert better["threshold"] == 0.43 and 1 <= len(better["suggestions"]) <= 3
    sizes = [len(s["changes"]) for s in better["suggestions"]]
    assert sizes == sorted(sizes)  # fewest changes first
    assert len({tuple(c["feature"] for c in s["changes"]) for s in better["suggestions"]}) == len(sizes)  # each set once
    for s in better["suggestions"]:
        assert s["probability"] >= 0.43 and s["confidence"] == "Medium"  # 60 training videos, inside the usual range
        assert s["gain"] == pytest.approx(s["probability"] - body["probability"], abs=2e-4)
        assert page.outside_usual(CHANNEL, s["duration_seconds"], s["publish_hour"], s["days_since_previous_upload"]) == []
        assert all(c["old"] != c["new"] for c in s["changes"])
        again = ask(duration_seconds=s["duration_seconds"], publish_hour=s["publish_hour"], publish_weekday=s["publish_weekday"],
                    days_since_previous_upload=s["days_since_previous_upload"])
        assert again["predicted_above"] is True and again["probability"] == pytest.approx(s["probability"], abs=1e-4)
        assert again["improvement"]["status"] == "already_above"
    length = next(c for s in better["suggestions"] for c in s["changes"] if c["feature"] == "length")
    assert length["old"] == "31 s" and length["label"] == "Length"


@needs_xgboost
def test_a_plan_already_above_the_threshold(client):
    better = client.get(f"{API}/plan", params={**QUERY, "duration_seconds": 600}).json()["improvement"]
    assert (better["status"], better["message"], better["suggestions"]) == (
        "already_above", "This plan is already above the channel's usual level.", [])


@needs_xgboost
def test_a_channel_with_fewer_than_twenty_training_videos_gets_no_suggestion(client):
    better = client.get(f"{API}/plan", params={**QUERY, "channel_id": C, "duration_seconds": 31}).json()["improvement"]
    assert (better["status"], better["message"], better["suggestions"]) == (
        "not_enough_history", "Not enough history to suggest changes.", [])


@needs_xgboost
def test_no_change_inside_the_usual_range_reaches_the_threshold(client):
    body = client.get(f"{API}/plan", params={**QUERY, "channel_id": D, "duration_seconds": 35, "publish_hour": 3}).json()
    better = body["improvement"]
    assert better["status"] == "none_reach" and better["suggestions"] == []
    assert better["message"] == page.IMPROVE_MESSAGES["none_reach"]
    assert body["probability"] <= better["best_probability"] < 0.43


@needs_xgboost
@pytest.mark.parametrize("plan, must_change", [({"duration_seconds": 1000}, "length"), ({"duration_seconds": 600, "publish_hour": 20}, "hour")])
def test_a_plan_above_the_threshold_but_outside_the_usual_range_gets_plans_inside_it(client, plan, must_change):
    """Dashboard addition, not part of the evaluated Refinement 1."""
    ask = lambda **changes: client.get(f"{API}/plan", params={**QUERY, **changes}).json()
    body = ask(**plan)
    assert body["predicted_above"] is True and body["confidence"] == "Low" and body["warnings"]
    better = body["improvement"]
    assert better["status"] == "outside_suggestions" and better["message"] == page.IMPROVE_MESSAGES["outside_suggestions"]
    assert better["message"].startswith("The estimate is above the usual level, but this plan is outside the channel's usual range")
    assert 1 <= len(better["suggestions"]) <= 3
    sizes = [len(s["changes"]) for s in better["suggestions"]]
    assert sizes == sorted(sizes) and len({tuple(c["feature"] for c in s["changes"]) for s in better["suggestions"]}) == len(sizes)
    for s in better["suggestions"]:
        assert must_change in {c["feature"] for c in s["changes"]}  # a value outside the range has to change
        assert s["probability"] >= 0.43 and s["confidence"] == "Medium"
        assert s["gain"] == pytest.approx(s["probability"] - body["probability"], abs=2e-4)  # may be negative here
        assert page.outside_usual(CHANNEL, s["duration_seconds"], s["publish_hour"], s["days_since_previous_upload"]) == []
        again = ask(duration_seconds=s["duration_seconds"], publish_hour=s["publish_hour"], publish_weekday=s["publish_weekday"],
                    days_since_previous_upload=s["days_since_previous_upload"])
        assert again["improvement"]["status"] == "already_above"  # inside and above: no search
    assert better["best_probability"] >= max(s["probability"] for s in better["suggestions"])


@needs_xgboost
def test_a_plan_above_the_threshold_but_outside_the_usual_range_where_no_plan_inside_reaches_it(client):
    body = client.get(f"{API}/plan", params={**QUERY, "channel_id": D, "duration_seconds": 1000, "publish_hour": 20}).json()
    assert body["predicted_above"] is True and body["confidence"] == "Low"
    better = body["improvement"]
    assert better["status"] == "outside_none_reach" and better["suggestions"] == []
    assert better["message"] == page.IMPROVE_MESSAGES["outside_none_reach"]
    assert better["message"].endswith("No plan inside the usual range reaches the usual level.")
    assert better["best_probability"] is not None and better["best_probability"] < 0.43


def test_a_plan_above_the_threshold_and_inside_the_usual_range_gets_no_search():
    """Without a model: the search is never reached."""
    better = page.improvement(None, COLUMNS, CHANNEL, page.plan_row(COLUMNS, CHANNEL, 120, "25", 2, 18, 0.25), 0.9, 0.43)
    assert better["status"] == "already_above" and better["best_probability"] is None


def test_short_and_long_videos_set_the_right_columns():
    short, long = (page.plan_row(COLUMNS, CHANNEL, seconds, "25", 0, 0, 0.1) for seconds in (60, 61))
    assert (short["duration_bucket_short"], short["duration_bucket_long"]) == (1.0, 0.0)
    assert (long["duration_bucket_short"], long["duration_bucket_long"]) == (0.0, 1.0)
    assert list(short) == COLUMNS  # nothing the model does not know
    assert (short["category_id_25"], short["category_id_24"], short["size_band_small"]) == (1.0, 0.0, 1.0)


def test_warnings_outside_what_the_channel_has_done():
    assert page.warnings(CHANNEL, 120, 18, 0.25) == []
    texts = page.warnings(CHANNEL, 601, 17, 2.5)
    assert len(texts) == 3
    assert "30 s to 10 min 0 s" in texts[0] and "Only 3 of this channel's 60" in texts[1] and "2.0 days" in texts[2]
    assert page.warnings(CHANNEL, 120, 3, 0.25) == ["This channel has no past videos published at this hour."]


@pytest.mark.parametrize("change", [{"duration_seconds": 0}, {"duration_seconds": 43_201}, {"publish_hour": 24}, {"publish_weekday": 7},
                                    {"category_id": "x"}, {"days_since_previous_upload": -1}, {"category_id": "24"}])
def test_invalid_plans_are_refused(client, change):  # 24 exists in the model, but this channel has not used it
    res = client.get(f"{API}/plan", params={**QUERY, **change})
    assert res.status_code == 422 and res.json()["error"]["code"] == "invalid_parameter"


def test_channel_without_enough_history_has_no_estimate(client):
    assert client.get(f"{API}/plan", params={**QUERY, "channel_id": B}).status_code == 404


def test_without_xgboost_only_the_plan_is_unavailable(client, monkeypatch):
    monkeypatch.setitem(sys.modules, "xgboost", None)  # import xgboost now fails
    message = "unavailable: install research/component_1/requirements-modeling.txt"
    body = client.get(API).json()
    assert body["plan"]["available"] is False and message in body["plan"]["message"]
    assert body["summary"] == RESULTS["summary"]
    assert client.get(f"{API}/videos", params={"channel_id": A}).status_code == 200
    assert client.get(f"{API}/opportunities", params={"channel_id": A}).status_code == 200
    res = client.get(f"{API}/plan", params=QUERY)
    assert res.status_code == 503 and message in res.json()["error"]["message"]


@pytest.mark.parametrize("damage", ["missing", "changed", "not json"])
def test_missing_or_damaged_files_are_a_503_without_paths(folder, damage):
    target = folder / "predictions.json"
    if damage == "missing":
        target.unlink()
    elif damage == "changed":
        target.write_text(target.read_text(encoding="utf-8").replace("0.7", "0.9"), encoding="utf-8")
    else:
        (folder / "manifest.json").write_text("{", encoding="utf-8")
    client = client_for(page.PredictionStore(folder))
    for path in ("", "/videos?channel_id=" + A, "/opportunities?channel_id=" + A, "/plan?" + "&".join(f"{k}={v}" for k, v in QUERY.items())):
        res = client.get(API + path)
        assert res.status_code == 503 and res.json()["error"]["code"] == "storage_unavailable"
        assert str(folder) not in res.text and "predictions.json" not in res.text


def test_the_holdout_test_is_served_as_exported(holdout_folder, monkeypatch):
    monkeypatch.setitem(sys.modules, "xgboost", None)  # not needed
    res = client_for(page.PredictionStore(holdout_folder)).get(HOLDOUT_API)
    assert res.status_code == 200 and res.json() == HOLDOUT


def test_an_export_without_the_holdout_test_is_a_404_and_the_rest_still_works(client):
    res = client.get(HOLDOUT_API)
    assert res.status_code == 404 and res.json()["error"]["code"] == "not_found"
    assert client.get(API).status_code == 200


@pytest.mark.parametrize("damage", ["changed", "missing"])
def test_a_damaged_holdout_file_is_a_503_without_paths(holdout_folder, damage):
    target = holdout_folder / "holdout.json"
    target.unlink() if damage == "missing" else target.write_text(target.read_text(encoding="utf-8").replace("0.6", "0.9"), encoding="utf-8")
    res = client_for(page.PredictionStore(holdout_folder)).get(HOLDOUT_API)
    assert res.status_code == 503 and res.json()["error"]["code"] == "storage_unavailable"
    assert str(holdout_folder) not in res.text and "holdout.json" not in res.text


def test_a_holdout_answer_with_a_channel_id_or_a_video_is_refused(holdout_folder):
    """The schema has no field for them, so a changed export cannot leak one through the API."""
    for extra in ({"channel_id": "UC_synthetic_x"}, {"video_id": "synthetic01"}):
        data = {**HOLDOUT, "channels": [{**UNSEEN, **extra}]}
        (holdout_folder / "holdout.json").write_text(json.dumps(data), encoding="utf-8")
        manifest = json.loads((holdout_folder / "manifest.json").read_text(encoding="utf-8"))
        manifest["files"]["holdout.json"] = hashlib.sha256((holdout_folder / "holdout.json").read_bytes()).hexdigest()
        (holdout_folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with pytest.raises(ResponseValidationError):
            client_for(page.PredictionStore(holdout_folder)).get(HOLDOUT_API)


def test_the_committed_holdout_test_is_served():
    """The documented results of 28 Dec 2026 (docs/component_1_model_data.md), by channel number only."""
    res = TestClient(create_app()).get(HOLDOUT_API)
    assert res.status_code == 200
    body = res.json()
    assert (body["channels_in_export"], body["channels_scored"], body["channels_in_metric"], body["videos"]) == (15, 12, 8, 560)
    assert round(body["primary"]["estimate"], 3) == 0.555 and body["derana_test"] == {"estimate": 0.702, "channels": 6}
    assert (round(body["primary"]["low"], 3), round(body["primary"]["high"], 3)) == (0.48, 0.619)
    assert round(next(s["roc_auc"] for s in body["strategies"] if s["strategy"] == "similarity_weighted"), 3) == 0.641
    assert round(body["difference"]["estimate"], 3) == 0.003
    assert [r["met"] for r in body["rules"]] == [False, False]
    assert [c["channel"] for c in body["channels"]] == list(range(1, 13))
    assert all(set(c) == HOLDOUT_CHANNEL_FIELDS for c in body["channels"])
    assert sum(c["counted"] for c in body["channels"]) == 8 and sum(c["videos"] for c in body["channels"]) == 560
    assert all("Derana" in c["neighbour"] or c["neighbour"] == "Dream Star" for c in body["channels"])  # owned channels only
    assert "UC" not in res.text and "video" not in res.text.replace("videos", "")


def test_run_5_is_served_as_exported_beside_run_4(run5_folder, monkeypatch):
    monkeypatch.setitem(sys.modules, "xgboost", None)  # not needed
    client = client_for(page.PredictionStore(run5_folder))
    res = client.get(RUN5_API)
    assert res.status_code == 200 and res.json() == RUN5
    assert client.get(API).json()["summary"] == RESULTS["summary"]  # run 4 unchanged


def test_an_export_without_run_5_is_a_404_and_the_rest_still_works(client):
    res = client.get(RUN5_API)
    assert res.status_code == 404 and res.json()["error"]["code"] == "not_found"
    assert client.get(API).status_code == 200


@pytest.mark.parametrize("damage", ["changed", "missing"])
def test_a_damaged_run_5_file_is_a_503_without_paths(run5_folder, damage):
    target = run5_folder / "run5.json"
    target.unlink() if damage == "missing" else target.write_text(target.read_text(encoding="utf-8").replace("0.75", "0.95"), encoding="utf-8")
    res = client_for(page.PredictionStore(run5_folder)).get(RUN5_API)
    assert res.status_code == 503 and res.json()["error"]["code"] == "storage_unavailable"
    assert str(run5_folder) not in res.text and "run5.json" not in res.text


def test_a_run_5_answer_with_a_video_or_its_text_is_refused(run5_folder):
    """The schema has no field for them, so a changed export cannot leak one through the API."""
    for data in ({**RUN5, "videos": [{"video_id": "synthetic01"}]}, {**RUN5, "primary": {**RUN5["primary"], "title": "x"}},
                 {**RUN5, "shap": {**RUN5["shap"], "top": [{**RUN5["shap"]["top"][0], "description": "x"}]}}):
        add_file(run5_folder, "run5.json", data)
        with pytest.raises(ResponseValidationError):
            client_for(page.PredictionStore(run5_folder)).get(RUN5_API)


def test_the_committed_run_5_results_are_served():
    """The documented run 5 results of 29 Dec 2026 (docs/component_1_model_data.md), once exported."""
    if not (page.ARTIFACTS / "run5.json").is_file():
        pytest.skip("run5.json is not exported yet")
    res = TestClient(create_app()).get(RUN5_API)
    assert res.status_code == 200
    primary = res.json()["primary"]
    assert [round(primary[k], 3) for k in ("run5", "run4", "difference", "low", "high")] == [0.782, 0.702, 0.081, 0.007, 0.159]
    assert primary["met"] is True and round(res.json()["shap"]["text_share"], 3) == 0.462
    assert "UC" not in res.text and "holdout" not in res.text.lower()


def test_the_committed_files_are_served():
    client = TestClient(create_app())
    body = client.get(API).json()
    assert len(body["channels"]) == 10 and len(body["plan"]["channels"]) == 8
    total = 0
    for channel in body["channels"]:
        videos = client.get(f"{API}/videos", params={"channel_id": channel["channel_id"]}).json()["videos"]
        assert len(videos) == channel["test_videos"]
        assert sum(v["above_baseline"] for v in videos) == channel["above_baseline"]
        total += len(videos)
    assert total == body["summary"]["test_period"]["videos"]
    for channel in body["plan"]["channels"]:
        best = client.get(f"{API}/opportunities", params={"channel_id": channel["channel_id"]}).json()
        assert all(not o["warnings"] for o in best["inside"]) and all(o["warnings"] and o["confidence"] == "Low" for o in best["outside"])


@needs_xgboost
def test_an_exported_opportunity_gives_the_same_answer_in_plan_a_video():
    client = TestClient(create_app())
    for c in client.get(API).json()["plan"]["channels"]:
        best = client.get(f"{API}/opportunities", params={"channel_id": c["channel_id"]}).json()
        for row in (best["inside"][:1] + best["outside"][:1]):
            plan = client.get(f"{API}/plan", params={"channel_id": c["channel_id"], **{k: row[k] for k in (
                "duration_seconds", "publish_weekday", "publish_hour", "category_id")}}).json()
            assert plan["predicted_above"] is True
            assert (plan["confidence"], plan["warnings"]) == (row["confidence"], row["warnings"])
            assert plan["probability"] == pytest.approx(row["probability"], abs=2e-4)


@needs_xgboost
def test_every_offered_channel_gives_an_estimate_for_its_typical_video():
    client = TestClient(create_app())
    for c in client.get(API).json()["plan"]["channels"]:
        res = client.get(f"{API}/plan", params={
            "channel_id": c["channel_id"], "duration_seconds": c["typical_length"], "publish_weekday": 0,
            "category_id": c["categories"][0]["category_id"], "publish_hour": c["typical_hour"]})
        assert res.status_code == 200, res.text
        assert 0 < res.json()["probability"] < 1 and res.json()["warnings"] == []
