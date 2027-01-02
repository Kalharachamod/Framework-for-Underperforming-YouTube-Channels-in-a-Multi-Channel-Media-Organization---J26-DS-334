"""fresh_week.py (docs/component_1_fresh_week_plan.md, "Scoring script") on synthetic data only.

TEST DATA (synthetic): invented videos, observations, titles and scores; tiny XGBoost models trained here in the
test, never by fresh_week.py. Channel ids are the 10 model channel ids of the plan (needed by the selection) and
one invented id; no real observation, export, text file or model is read, except the plan's hash tables. The tests
check the rules and intervals, each refusal and its order, the union rule, the heuristics, the described measures
and that the result is written once and not at all if the script stops.
"""
import contextlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import pyarrow as pa

ROOT = Path(__file__).resolve().parents[2]
SOURCE_PATH = ROOT / "research/component_1/modeling/fresh_week.py"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fw = _load("c1_fresh_week", SOURCE_PATH)
h, hr5, tf, ds, ev = fw.holdout, fw.holdout_run5, fw.text_features, fw.dataset, fw.evaluate
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")
HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None
LABEL, B4, A4, B5, A5 = fw.LABEL, fw.B4, fw.A4, fw.B5, fw.A5
C4, C5 = fw.column(fw.CHANNEL_ONLY, "run4"), fw.column(fw.CHANNEL_ONLY, "run5")
THRESHOLDS = {"run4": fw.RUN4_THRESHOLD, "run5": fw.RUN5_THRESHOLD}
COLOMBO = "Asia/Colombo"


def utc(text):
    return pd.Timestamp(text, tz="UTC")


# Synthetic scored rows --------------------------------------------------------------------------

def scored_frame(sizes=(("UCsynA", 14), ("UCsynB", 12), ("UCsynC", 5)), seed=7):
    """Scored rows with labels of both classes; run 5 B separates the classes better than run 4 B."""
    rng = np.random.default_rng(seed)
    rows = []
    for channel, n in sizes:
        for i in range(n):
            rows.append({"video_id": f"vid{channel[-1]}{i:04d}", "channel_id": channel,
                         "published_at": utc("2026-12-14T00:00") + pd.Timedelta(hours=5 * i), LABEL: i % 2})
    out = pd.DataFrame(rows)
    y = out[LABEL].to_numpy()
    out[B4] = np.clip(0.4 + 0.15 * y + rng.normal(0, 0.15, len(y)), 0, 1)
    out[A4] = rng.uniform(0, 1, len(y))
    out[C4] = rng.uniform(0, 1, len(y))
    out[B5] = np.clip(0.3 + 0.4 * y + rng.normal(0, 0.05, len(y)), 0, 1)
    out[A5] = rng.uniform(0, 1, len(y))
    out[C5] = rng.uniform(0, 1, len(y))
    out["length_rule"] = rng.integers(30, 900, len(y)).astype(float)
    out["hour_rule"] = rng.uniform(0, 1, len(y))
    out["offset_hours"] = np.r_[[20.0, -18.0, 13.0], rng.uniform(-11, 11, len(y) - 3)]
    out["gap"] = np.arange(len(y)) % 4 == 0
    return out


COLUMNS = [B4, A4, C4, B5, A5, C5, "length_rule", "hour_rule"]


def fake_result(scored=None):
    scored = scored_frame() if scored is None else scored
    names = {"UCsynA": "Synthetic channel A"}
    week = scored.assign(**{ds.STATUS: "ok"})
    union = {"missing_rows": 0, "missing_videos": 0, "source": "fresh export", "rows": 100}
    statuses = pd.DataFrame({"channel_id": ["UCsynA"], **{s: [1 if s == "ok" else 0] for s in fw.labels.STATUSES}})
    return {
        "scored": scored, "columns": COLUMNS, "evaluation": fw.evaluate_scores(scored, COLUMNS, THRESHOLDS, names),
        "statuses": statuses, "excluded": {"UCsynOther": 3}, "bstar": {"run4": None, "run5": "the columns differ"},
        "channel_only": {"run4": {"UCsynA": "model", "UCsynB": "fallback_few_videos"}}, "union": union,
        "week_videos": len(scored) + 3,
        "checks": {
            "nights": [{"date": "2026-12-14", "rows": 5, "runs": 1, "videos": 5}],
            "missed_night": {"date": "2026-12-25", "confirmed": True},
            "offsets": fw.offset_table(scored, week, utc("2026-12-23T21:00"), utc("2026-12-25T21:00")),
            "first_observations": {"videos": 0},
            "consistency": {"missing_rows": union,
                            "training_slice": {"freeze_rows": 9, "fresh_rows_before_14_dec": 9, "rows_in_both": 9,
                                               "content_sha256": "c" * 64, "content_equal_to_freeze": True,
                                               "rows_differing_by_column": {}},
                            "test_week_inputs": {"rebuilt_from": "fresh export", "saved_videos": 4, "videos_missing": 0,
                                                 "columns_equal": True, "videos_differing": 0, "columns_differing": {}}},
        },
    }, names


# Settings ---------------------------------------------------------------------------------------

class SettingsTests(unittest.TestCase):
    def test_the_pre_registered_settings(self):
        self.assertEqual(fw.PERIOD_START, utc("2026-12-13T18:30"))
        self.assertEqual(fw.PERIOD_END, utc("2026-12-20T18:30"))
        self.assertEqual(fw.SPLIT_AT, pd.Timestamp("2026-12-14 00:00", tz=COLOMBO))
        self.assertEqual(fw.GAP_AT, pd.Timestamp("2026-12-25 00:00", tz=COLOMBO))
        self.assertEqual((fw.RUN4_THRESHOLD, round(fw.RUN5_THRESHOLD, 6)), (0.432139, 0.372174))
        self.assertEqual((ev.REPLICATES, ev.SEED, ev.MIN_CHANNEL_ROWS, ev.PRIMARY), (5000, 42, 10, "mean_channel_roc_auc"))
        self.assertEqual((fw.OFFSET_LIMIT, fw.OFFSET_BANDS[-1], fw.HOUR_MIN_VIDEOS, fw.LENGTH_MISSING), (12.0, (18.0, 24.0), 5, -1.0))
        self.assertEqual((fw.FREEZE_NAME, fw.RUN4, fw.RUN5, fw.OUT_NAME), ("freeze_2026-12-13", "run4_final", "run5_text", "fresh_week"))
        self.assertEqual(list(fw.RULES), ["R1", "R2", "R3", "R4"])
        self.assertEqual(fw.FRESH_DIR.name, "fresh_week_2026-12-28")

    def test_the_channels_are_the_plans_similarity_weighted_channels(self):
        rows = re.findall(r"`models/similarity_weighted__(UC[\w-]+)\.json`", fw.PLAN.read_text(encoding="utf-8"))
        self.assertEqual(sorted(set(rows)), list(fw.CHANNELS))
        self.assertEqual(len(fw.CHANNELS), 10)

    def test_the_plans_hash_tables_list_31_files_per_run(self):
        recorded = fw.plan_hashes(fw.check_plan())
        for run in (fw.RUN4, fw.RUN5):
            self.assertEqual(len(recorded[run]), 31, run)
            self.assertIn("models/index.csv", recorded[run])
            self.assertTrue(all(re.fullmatch(r"[0-9a-f]{64}", v) for v in recorded[run].values()))
        self.assertNotEqual(recorded[fw.RUN4]["models/index.csv"], recorded[fw.RUN5]["models/index.csv"])

    def test_the_script_trains_nothing_connects_nowhere_and_handles_no_text(self):
        for word in ("xgboost.train", ".fit(", "psycopg", "C1_MODEL_DB_URL", "urllib", "getenv", "environ", "peer_key",
                     '"title"', '"description"', '"tags"', "load_holdout_text", "holdout_side"):
            self.assertNotIn(word, SOURCE, word)


# Plan hashes (refusal 2) ------------------------------------------------------------------------

def plan_with_tables(run_dirs, extra=()):
    file_hash = ds.freeze.file_sha256
    lines = ["# plan", "", fw.PLAN_SECTION, "", "- R1", "", fw.FROZEN_SECTION, ""]
    for run, run_dir in run_dirs:
        lines += [f"**{run}**", "", "| File | Strategy | Channel | SHA-256 |", "|---|---|---|---|"]
        index = pd.read_csv(run_dir / "models/index.csv")
        for name in ["index.csv", *index["file"], *extra]:
            path = run_dir / "models" / name
            value = file_hash(path) if path.is_file() else "0" * 64
            lines.append(f"| `models/{name}` | s | c | `{value}` |")
        lines.append("")
    return "\n".join(lines + ["## Order of work", ""])


def synthetic_run(run_dir, files=("traditional_pooled__all_channels.json", "similarity_weighted__UCsynA.json")):
    (run_dir / "models").mkdir(parents=True)
    rows = []
    for i, name in enumerate(files):
        (run_dir / "models" / name).write_text(f"{{\"model\": {i}, \"run\": \"{run_dir.name}\"}}", encoding="utf-8")
        strategy, channel = name[:-5].split("__")
        rows.append({"strategy": strategy, "channel_id": channel, "file": name})
    pd.DataFrame(rows).to_csv(run_dir / "models/index.csv", index=False)


class PlanHashTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run4, self.run5 = Path(tmp.name) / "run4_final", Path(tmp.name) / "run5_text"
        synthetic_run(self.run4)
        synthetic_run(self.run5, files=("traditional_pooled__all_channels.json", "similarity_weighted__UCsynA.json",
                                        "channel_only__UCsynA.json"))
        self.recorded = fw.plan_hashes(plan_with_tables([(fw.RUN4, self.run4), (fw.RUN5, self.run5)]))

    def test_equal_hashes_pass_and_every_file_is_counted(self):
        self.assertEqual(fw.check_model_hashes(self.run4, self.recorded[fw.RUN4], "run 4"), 3)
        self.assertEqual(fw.check_model_hashes(self.run5, self.recorded[fw.RUN5], "run 5"), 4)

    def test_a_changed_missing_or_unlisted_file_is_refused(self):
        cases = {
            "similarity_weighted__UCsynA.json does not have": lambda: (self.run4 / "models/similarity_weighted__UCsynA.json").write_text("x"),
            "traditional_pooled__all_channels.json does not have": lambda: (self.run4 / "models/traditional_pooled__all_channels.json").unlink(),
            "index.csv does not have": lambda: (self.run4 / "models/index.csv").write_text("strategy,channel_id,file\n"),
        }
        for message, break_it in cases.items():
            with self.subTest(message=message):
                self.setUp()
                break_it()
                with self.assertRaisesRegex(fw.FreshWeekError, message):
                    fw.check_model_hashes(self.run4, self.recorded[fw.RUN4], "run 4")
        self.setUp()
        extra = fw.plan_hashes(plan_with_tables([(fw.RUN4, self.run4), (fw.RUN5, self.run5)], extra=("channel_only__UCsynB.json",)))
        with self.assertRaisesRegex(fw.FreshWeekError, "not those listed in the plan"):
            fw.check_model_hashes(self.run4, extra[fw.RUN4], "run 4")
        fewer = dict(self.recorded[fw.RUN4])
        fewer.pop("models/similarity_weighted__UCsynA.json")
        with self.assertRaisesRegex(fw.FreshWeekError, "not those listed in the plan"):
            fw.check_model_hashes(self.run4, fewer, "run 4")

    def test_the_run_tables_are_kept_apart_and_a_broken_plan_is_refused(self):
        self.assertNotEqual(self.recorded[fw.RUN4]["models/index.csv"], self.recorded[fw.RUN5]["models/index.csv"])
        with self.assertRaisesRegex(fw.FreshWeekError, "does not have"):
            fw.check_model_hashes(self.run4, self.recorded[fw.RUN5], "run 4")
        text = plan_with_tables([(fw.RUN4, self.run4), (fw.RUN5, self.run5)])
        for message, broken in {"Frozen models": text.replace(fw.FROZEN_SECTION, "## Models"),
                                "run5_text table": text.replace("**run5_text**", "run5"),
                                "twice": text.replace("| `models/index.csv`", "| `models/index.csv` | a | b | `" + "1" * 64
                                                      + "` |\n| `models/index.csv`", 1)}.items():
            with self.subTest(message=message), self.assertRaisesRegex(fw.FreshWeekError, message):
                fw.plan_hashes(broken)


# Union rule ---------------------------------------------------------------------------------------

def obs_rows(keys, views=100):
    return pd.DataFrame({"video_id": [k[0] for k in keys], "observed_at": [utc(k[1]) for k in keys],
                         "view_count": views, "duration_seconds": 60})


class UnionTests(unittest.TestCase):
    FREEZE = [("v1", "2026-12-10T21:00"), ("v1", "2026-12-11T21:00"), ("v2", "2026-12-12T21:00"), ("v2", "2026-12-13T18:00")]
    AFTER = [("v1", "2026-12-14T21:00"), ("v3", "2026-12-15T21:00"), ("v2", "2026-12-13T18:30")]

    def test_nothing_missing_uses_the_fresh_export_alone(self):
        obs_d = obs_rows(self.FREEZE)
        obs_f = obs_rows(self.FREEZE + self.AFTER, views=200)
        obs, info = fw.observations(obs_d, obs_f)
        self.assertIs(obs, obs_f)
        self.assertEqual(info, {"missing_rows": 0, "missing_videos": 0, "source": "fresh export", "rows": 7})

    def test_a_missing_row_builds_the_union_of_freeze_before_and_fresh_from_14_dec(self):
        obs_d = obs_rows(self.FREEZE)
        obs_f = obs_rows(self.FREEZE[1:] + self.AFTER, views=200)  # one freeze row purged; fresh values differ
        self.assertEqual(len(fw.missing_rows(obs_d, obs_f)), 1)
        obs, info = fw.observations(obs_d, obs_f)
        self.assertEqual((info["source"], info["missing_rows"], info["missing_videos"]), ("union", 1, 1))
        self.assertEqual((info["freeze_rows"], info["fresh_rows"], info["rows"]), (4, 3, 7))
        before = obs[obs["observed_at"] < fw.SPLIT_AT]
        self.assertTrue((before["view_count"] == 100).all())  # the freeze's rows, not the fresh export's
        self.assertTrue((obs[obs["observed_at"] >= fw.SPLIT_AT]["view_count"] == 200).all())
        self.assertFalse(obs.duplicated(["video_id", "observed_at"]).any())
        self.assertEqual(list(obs["video_id"]), sorted(obs["video_id"]))
        self.assertIn(("v2", utc("2026-12-13T18:30")), set(zip(obs["video_id"], obs["observed_at"])))  # 00:00 Colombo: fresh

    def test_missing_is_by_video_and_observation_time(self):
        obs_d = obs_rows([("v1", "2026-12-10T21:00")])
        obs_f = obs_rows([("v1", "2026-12-10T21:01")])
        self.assertEqual(len(fw.missing_rows(obs_d, obs_f)), 1)
        self.assertEqual(len(fw.missing_rows(obs_d, obs_rows([("v1", "2026-12-10T21:00")]))), 0)


# Rules and intervals ----------------------------------------------------------------------------

class RuleTests(unittest.TestCase):
    def test_the_four_rules_use_the_pre_registered_comparisons(self):
        scored = scored_frame()
        spans = fw.rule_intervals(scored)
        y, channels = scored[LABEL].to_numpy(), scored["channel_id"].to_numpy()
        half = np.full(len(y), 0.5)
        expected = {"R1": (scored[B4], half, 0.5), "R2": (scored[B5], half, 0.5),
                    "R3": (scored[B5], scored[A4] * 0 + scored[B4], 0.0), "R4": (scored[B4], scored[A4], 0.0)}
        for rule, (first, second, shift) in expected.items():
            b = ev.bootstrap_difference(y, channels, np.asarray(first), np.asarray(second))
            self.assertAlmostEqual(spans[rule]["estimate"], b["difference"] + shift, places=12)
            self.assertAlmostEqual(spans[rule]["low"], b["low"] + shift, places=12)
            self.assertAlmostEqual(spans[rule]["high"], b["high"] + shift, places=12)
            self.assertEqual(spans[rule]["channels"], 2)  # the 5-video channel is not counted
        self.assertAlmostEqual(spans["R1"]["estimate"], ev.mean_channel_auc(scored.assign(score=scored[B4]), LABEL), places=12)

    def test_the_rules_share_the_same_resamples(self):
        scored = scored_frame()
        calls = []
        original = ev.bootstrap_difference

        def record(y, channels, first, second, *args, **kwargs):
            calls.append((y.copy(), channels.copy(), kwargs.get("replicates", ev.REPLICATES)))
            return original(y, channels, first, second, *args, **kwargs)
        with patch.object(ev, "bootstrap_difference", record):
            fw.rule_intervals(scored)
        self.assertEqual(len(calls), 4)
        for y, channels, replicates in calls[1:]:
            np.testing.assert_array_equal(y, calls[0][0])
            np.testing.assert_array_equal(channels, calls[0][1])
            self.assertEqual(replicates, 5000)
        self.assertEqual(fw.rule_intervals(scored), fw.rule_intervals(scored))  # seed 42 on every call

    def test_rules_are_strict_and_undefined_meets_none(self):
        spans = {r: {"low": v} for r, v in (("R1", 0.5), ("R2", 0.5001), ("R3", 0.0), ("R4", 1e-9))}
        self.assertEqual(fw.decisions(spans), {"R1": False, "R2": True, "R3": False, "R4": True})
        nan = {r: {"low": np.nan} for r in fw.RULES}
        self.assertEqual(fw.decisions(nan), dict.fromkeys(fw.RULES, False))

    def test_no_counted_channel_defines_nothing_and_claims_nothing(self):
        few = scored_frame(sizes=(("UCsynA", 9), ("UCsynB", 6)))
        one_class = scored_frame().assign(**{LABEL: 1})
        for scored in (few, one_class):
            spans = fw.rule_intervals(scored)
            self.assertTrue(all(np.isnan(s["low"]) and s["channels"] == 0 for s in spans.values()))
            result = fw.evaluate_scores(scored, COLUMNS, THRESHOLDS, {})
            self.assertEqual(result["decisions"], dict.fromkeys(fw.RULES, False))
            self.assertEqual(result["counted"], [])

    def test_the_sensitivity_check_drops_offsets_over_12_hours_and_recounts_channels(self):
        scored = scored_frame(sizes=(("UCsynA", 14), ("UCsynB", 11)))
        scored.loc[scored["channel_id"] == "UCsynB", "offset_hours"] = [13.0, -12.5] + [1.0] * 9
        scored.loc[scored["channel_id"] == "UCsynA", "offset_hours"] = 12.0  # exactly 12 h stays
        result = fw.evaluate_scores(scored, COLUMNS, THRESHOLDS, {})
        sens = result["sensitivity"]
        self.assertEqual((sens["videos"], sens["left_out"]), (23, 2))
        self.assertEqual(result["counted"], ["UCsynA", "UCsynB"])
        self.assertEqual(sens["counted"], ["UCsynA"])  # 9 videos left: no longer counted
        self.assertEqual(sens["rules"]["R1"]["channels"], 1)
        samples = result["metrics"]["sample"].unique().tolist()
        self.assertEqual(samples, ["all", "offset within 12 h"])

    def test_classes_at_the_fixed_thresholds_and_the_majority_class(self):
        scored = scored_frame()
        table = fw.classification(scored, THRESHOLDS).set_index("model")
        self.assertEqual(table.at[B4, "threshold"], 0.432139)
        self.assertEqual(table.at[B5, "threshold"], fw.RUN5_THRESHOLD)
        y = scored[LABEL].to_numpy()
        self.assertAlmostEqual(table.at[B4, "predicted_positive_rate"], float((scored[B4] >= 0.432139).mean()))
        self.assertEqual(table.at["majority class", "predicted_positive_rate"], 0.0)
        self.assertAlmostEqual(table.at["majority class", "accuracy"], 1 - y.mean())

    def test_every_model_and_heuristic_has_metrics_and_channels_have_names(self):
        scored = scored_frame()
        result = fw.evaluate_scores(scored, COLUMNS, THRESHOLDS, {"UCsynA": "Synthetic channel A"})
        self.assertEqual(result["metrics"][result["metrics"]["sample"] == "all"]["model"].tolist(), COLUMNS)
        self.assertEqual(set(result["metrics"]["channels"].unique()), {2})
        channels = result["channels"].set_index("channel_id")
        self.assertEqual(channels.at["UCsynA", "channel"], "Synthetic channel A")
        self.assertEqual(channels.at["UCsynB", "channel"], "UCsynB")
        self.assertEqual([c for c in channels.columns if c.startswith("roc_auc_")], [f"roc_auc_{c}" for c in COLUMNS])


# Heuristics ---------------------------------------------------------------------------------------

class HeuristicTests(unittest.TestCase):
    def test_length_rule_scores_duration_and_missing_lowest(self):
        rows = pd.DataFrame({"duration_seconds": pd.array([30, None, 600], dtype="Int64")})
        np.testing.assert_array_equal(fw.length_rule(rows), [30.0, -1.0, 600.0])

    def test_hour_rule_uses_the_training_hour_rate_then_the_channel_rate(self):
        train = pd.DataFrame({"channel_id": ["UCa"] * 9 + ["UCb"] * 2,
                              "publish_hour": pd.array([3] * 5 + [4] * 4 + [3] * 2, dtype="Int64"),
                              LABEL: [1, 1, 1, 0, 0, 0, 0, 0, 1, 1, 1]})
        rows = pd.DataFrame({"channel_id": ["UCa", "UCa", "UCa", "UCb", "UCnew"],
                             "publish_hour": pd.array([3, 4, 7, 3, 3], dtype="Int64"), LABEL: [0, 0, 0, 0, 0]})
        everyone = train[LABEL].mean()
        np.testing.assert_allclose(fw.hour_rule(train, rows), [0.6, 4 / 9, 4 / 9, 1.0, everyone])
        flipped = rows.assign(**{LABEL: 1})
        np.testing.assert_array_equal(fw.hour_rule(train, rows), fw.hour_rule(train, flipped))  # fresh labels unused


# Rows, inputs and checks --------------------------------------------------------------------------

class RowTests(unittest.TestCase):
    def setUp(self):
        a, b = fw.CHANNELS[0], fw.CHANNELS[1]
        published = ["2026-12-13T18:29:59", "2026-12-13T18:30", "2026-12-16T10:00", "2026-12-20T18:29:59",
                     "2026-12-20T18:30", "2026-12-17T00:00", "2026-12-18T00:00"]
        self.table = pd.DataFrame({
            "video_id": [f"v{i}" for i in range(7)], "channel_id": [a, a, b, b, a, "UCsynOther", a],
            "published_at": [utc(p) for p in published],
            ds.STATUS: ["ok", "ok", "censored", "ok", "ok", "ok", "no_snapshot"], LABEL: [1, 0, pd.NA, 1, 1, 0, pd.NA]})

    def test_the_week_the_scored_videos_statuses_and_excluded_channels(self):
        week = fw.week_rows(self.table)
        self.assertEqual(week["video_id"].tolist(), ["v1", "v2", "v3", "v5", "v6"])
        scored = fw.scored_rows(week)
        self.assertEqual(scored["video_id"].tolist(), ["v1", "v3"])
        self.assertEqual(scored[LABEL].dtype, np.int64)
        counts = fw.status_counts(week).set_index("channel_id")
        self.assertEqual(len(counts), 10)
        self.assertEqual(counts.loc[fw.CHANNELS[0], ["ok", "no_snapshot", "censored"]].tolist(), [1, 1, 0])
        self.assertEqual(counts.loc[fw.CHANNELS[1], ["ok", "censored"]].tolist(), [1, 1])
        self.assertEqual(fw.excluded_channels(week), {"UCsynOther": 1})

    def test_same_inputs_reports_counts_only(self):
        saved = pd.DataFrame({"a": [1.0, 2.0], "b": [np.nan, 4.0]}, index=pd.Index(["v1", "v2"], name="video_id"))
        self.assertIsNone(fw.same_inputs(saved.iloc[::-1], saved))
        self.assertEqual(fw.same_inputs(saved[["b", "a"]], saved), "the columns differ")
        self.assertEqual(fw.same_inputs(saved.iloc[:1], saved), "the videos differ")
        changed = saved.copy()
        changed.loc["v2", "b"] = 5.0
        self.assertEqual(fw.same_inputs(changed, saved), "1 videos differ in 1 columns")

    def test_offsets_bands_and_gap_videos(self):
        obs = obs_rows([("v1", "2026-12-23T21:00"), ("v1", "2026-12-24T18:29"), ("v2", "2026-12-25T21:00"),
                        ("v2", "2026-12-26T21:00")])
        before, after = fw.gap_times(obs)
        self.assertEqual((before, after), (utc("2026-12-24T18:29"), utc("2026-12-25T21:00")))
        scored = pd.DataFrame({"published_at": [utc("2026-12-18T00:00"), utc("2026-12-15T00:00"), utc("2026-12-17T18:30"),
                                                utc("2026-12-16T00:00")],
                               "offset_hours": [24.0, -6.0, 18.0, 5.99]})
        scored["gap"] = fw.in_gap(scored["published_at"], before, after)
        self.assertEqual(scored["gap"].tolist(), [True, False, True, False])
        week = pd.DataFrame({"channel_id": [fw.CHANNELS[0]] * 2 + ["UCsynOther"], ds.STATUS: ["no_snapshot", "ok", "no_snapshot"],
                             "published_at": [utc("2026-12-18T01:00"), utc("2026-12-15T00:00"), utc("2026-12-18T01:00")]})
        table = fw.offset_table(scored, week, before, after)
        bands = {b["band"]: (b["gap"], b["other"]) for b in table["bands"]}
        self.assertEqual(bands, {"0-6 h": (0, 1), "6-12 h": (0, 1), "12-18 h": (0, 0), "18-24 h": (2, 0)})
        self.assertEqual((table["gap_videos_scored"], table["other_videos_scored"], table["gap_videos_no_snapshot"]), (2, 2, 1))

    def test_first_observations(self):
        week = pd.DataFrame({"video_id": ["v1", "v2", "v3", "v4"], "channel_id": [fw.CHANNELS[0]] * 3 + ["UCsynOther"],
                             "published_at": [utc("2026-12-14T00:00")] * 4})
        obs = obs_rows([("v1", "2026-12-14T02:00"), ("v1", "2026-12-15T02:00"), ("v2", "2026-12-15T06:00"),
                        ("v3", "2026-12-22T01:00"), ("v4", "2026-12-14T01:00")])
        first = fw.first_observations(obs, week)
        self.assertEqual((first["videos"], first["after_day_1"], first["after_day_7"]), (3, 2, 1))
        self.assertEqual((first["hours_min"], first["hours_max"]), (2.0, 193.0))

    def test_the_training_slice_against_the_freeze(self):
        obs_d = obs_rows([("v1", "2026-12-10T21:00"), ("v2", "2026-12-11T21:00")])
        manifest_d = {"content_sha256": ds.freeze.content_sha256(pa.Table.from_pandas(obs_d, preserve_index=False))}
        fresh = pd.concat([obs_d, obs_rows([("v3", "2026-12-14T21:00")])], ignore_index=True)
        same = fw.training_slice(obs_d, pa.Table.from_pandas(fresh, preserve_index=False), manifest_d)
        self.assertEqual((same["fresh_rows_before_14_dec"], same["rows_in_both"], same["content_equal_to_freeze"]), (2, 2, True))
        self.assertEqual(same["rows_differing_by_column"], {})
        fresh.loc[0, "duration_seconds"] = 61  # the view joins the current duration
        changed = fw.training_slice(obs_d, pa.Table.from_pandas(fresh, preserve_index=False), manifest_d)
        self.assertEqual((changed["content_equal_to_freeze"], changed["rows_differing_by_column"]), (False, {"duration_seconds": 1}))


# Scoring with saved models ------------------------------------------------------------------------

def booster(X, y, seed=0):
    import xgboost
    return xgboost.train({"objective": "binary:logistic", "max_depth": 2, "nthread": 1, "seed": seed},
                         xgboost.DMatrix(X.to_numpy(dtype="float64"), np.asarray(y), feature_names=list(X.columns)), 4)


def save_models(run_dir, entries):
    """entries: (strategy, channel, model); index.csv as final.write_models writes it."""
    (run_dir / "models").mkdir(parents=True, exist_ok=True)
    rows = []
    for strategy, channel, model in entries:
        file = f"{strategy}__{channel}.json"
        model.save_model(run_dir / "models" / file)
        rows.append({"strategy": strategy, "channel_id": channel, "file": file,
                     "inputs": "bstar" if strategy.endswith("_bstar") else "base"})
    pd.DataFrame(rows).to_csv(run_dir / "models/index.csv", index=False)


@unittest.skipUnless(HAS_XGBOOST, "xgboost is not installed")
class ScoringTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name) / "run"
        rng = np.random.default_rng(3)
        ids = pd.Index([f"v{i:02d}" for i in range(40)], name="video_id")
        self.X = pd.DataFrame({"f1": rng.uniform(0, 1, 40), "f2": rng.uniform(0, 1, 40)}, index=ids)
        self.Xb = self.X.assign(b_star=rng.uniform(0, 1, 40))
        y1, y2 = (self.X["f1"] > 0.5).astype(int), (self.X["f2"] > 0.5).astype(int)
        save_models(self.run_dir, [
            (fw.SIMILARITY, "UCsynA", booster(self.X, y1)), (fw.SIMILARITY, "UCsynB", booster(self.X, y2)),
            (fw.POOLED_STRATEGY, fw.POOLED, booster(self.X, y1)), (fw.CHANNEL_ONLY, "UCsynA", booster(self.X, y2)),
            (fw.TP_BSTAR, fw.POOLED, booster(self.Xb, y1)), (fw.SW_BSTAR, "UCsynA", booster(self.Xb, y2)),
            (fw.SW_BSTAR, "UCsynB", booster(self.Xb, y1))])
        self.rows = pd.DataFrame({"video_id": list(ids[::-1]), "channel_id": ["UCsynA", "UCsynB"] * 20})
        self.train = pd.DataFrame({"channel_id": ["UCsynA"] * 30 + ["UCsynB"] * 4, LABEL: [1] * 10 + [0] * 20 + [1, 0, 0, 0]})

    def test_each_video_is_scored_by_its_own_channels_model_and_channel_only_falls_back(self):
        models = fw.load_run_models(self.run_dir)
        scores, sources = fw.score_run("run4", models, self.X, self.Xb, self.rows, self.train)
        X = self.X.loc[self.rows["video_id"]]
        own = self.rows["channel_id"].eq("UCsynA").to_numpy()
        np.testing.assert_allclose(scores.loc[own, B4], h.predict(models[fw.SIMILARITY]["UCsynA"], X[own]))
        np.testing.assert_allclose(scores.loc[~own, B4], h.predict(models[fw.SIMILARITY]["UCsynB"], X[~own]))
        np.testing.assert_allclose(scores[A4], h.predict(models[fw.POOLED_STRATEGY], X))
        np.testing.assert_allclose(scores.loc[own, C4], h.predict(models[fw.CHANNEL_ONLY]["UCsynA"], X[own]))
        np.testing.assert_allclose(scores.loc[~own, C4], 0.25)  # UCsynB: its own training rate, 1 of 4
        self.assertEqual(sources, {"UCsynA": "model", "UCsynB": "fallback_few_videos"})
        Xb = self.Xb.loc[self.rows["video_id"]]
        np.testing.assert_allclose(scores.loc[~own, fw.column(fw.SW_BSTAR, "run4")], h.predict(models[fw.SW_BSTAR]["UCsynB"], Xb[~own]))
        self.assertEqual(list(scores.columns), [B4, A4, C4, "run4_traditional_pooled_bstar", "run4_similarity_weighted_bstar"])
        without, _ = fw.score_run("run4", models, self.X, None, self.rows, self.train)
        self.assertEqual(list(without.columns), [B4, A4, C4])
        no_train, sources = fw.score_run("run4", models, self.X, None, self.rows, self.train[self.train["channel_id"] == "UCsynA"])
        self.assertEqual(sources["UCsynB"], "fallback_no_training_videos")
        np.testing.assert_allclose(no_train.loc[~own, C4], 1 / 3)

    def test_a_channel_without_a_similarity_model_or_a_broken_index_is_refused(self):
        models = fw.load_run_models(self.run_dir)
        rows = self.rows.assign(channel_id=["UCsynA", "UCsynZ"] * 20)
        with self.assertRaisesRegex(fw.FreshWeekError, "1 scored channels have no saved model"):
            fw.score_run("run4", models, self.X, None, rows, self.train)
        index = pd.read_csv(self.run_dir / "models/index.csv")
        index.loc[len(index)] = ["traditional_pooled", "UCsynA", index.at[0, "file"], "base"]
        index.to_csv(self.run_dir / "models/index.csv", index=False)
        with self.assertRaisesRegex(fw.FreshWeekError, "no single traditional_pooled model"):
            fw.load_run_models(self.run_dir)
        index.loc[len(index) - 1, "strategy"] = "other"
        index.to_csv(self.run_dir / "models/index.csv", index=False)
        with self.assertRaisesRegex(fw.FreshWeekError, "unknown strategy"):
            fw.load_run_models(self.run_dir)


# The whole scoring step on synthetic observations -------------------------------------------------

NIGHT = "20:45"  # about 02:15 Colombo
SUBSCRIBERS = (40_000, 400_000, 3_000_000, 20_000)


def synthetic_observations(channels, seed=11):
    """Videos every 6 hours from 1 Oct to 20 Dec 2026 on each channel; one snapshot a night for 9 days after publish;
    no run on the night of 25 Dec 2026 Colombo. The views depend on an invented quality and on the duration."""
    rng = np.random.default_rng(seed)
    nights = [t for t in pd.date_range(utc(f"2026-09-30T{NIGHT}"), utc(f"2026-12-28T{NIGHT}"), freq="D")
              if t != utc(f"2026-12-24T{NIGHT}")]
    nights = pd.DatetimeIndex(nights)
    rows = []
    for c, channel in enumerate(channels):
        published = pd.date_range(utc("2026-10-01T03:00") + pd.Timedelta(hours=c), utc("2026-12-20T18:00"), freq="6h")
        for i, at in enumerate(published):
            duration = int(rng.choice([45, 300, 1200]))
            quality = rng.normal(0, 0.6) + (0.3 if duration > 60 else -0.3)
            category = "29" if (at >= fw.PERIOD_START and i % 7 == 0) else ("24" if i % 3 else "25")
            for night in nights[(nights > at) & (nights <= at + pd.Timedelta(days=9))]:
                age = (night - at) / pd.Timedelta(days=1)
                views = int(1000 * np.exp(quality) * age ** 0.5 * (1 + c))
                rows.append({"video_id": f"vid{c}x{i:05d}", "channel_id": channel, "organization_id": "derana",
                             "observed_at": night, "run_id": f"run{night.date()}", "view_count": views,
                             "like_count": views // 50, "comment_count": views // 500, "published_at": at,
                             "duration_seconds": duration, "category_id": category, "channel_observed_at": night,
                             "subscriber_count": SUBSCRIBERS[c] + int(age), "channel_view_count": 10 ** 7,
                             "channel_video_count": 900})
    return pd.DataFrame(rows).sort_values(["video_id", "observed_at"]).reset_index(drop=True)


def invented_text(video_ids):
    """Invented titles, descriptions and tags, never printed."""
    return pd.DataFrame([{"video_id": v, "title": f"Invented title {i}!" + "?" * (i % 3),
                          "description": "line one\nline two" if i % 2 else "", "tags": ["a", "b"][: i % 3]}
                         for i, v in enumerate(video_ids)])


@unittest.skipUnless(HAS_XGBOOST, "xgboost is not installed")
class AnalyseTests(unittest.TestCase):
    """analyse() end to end: rows, inputs, scores from saved models, B* check, rules, offsets and checks."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.model_channels = list(fw.CHANNELS[:3])
        obs = synthetic_observations([*cls.model_channels, "UCsynOther"])
        cls.cutoff_d, cutoff_f = utc("2026-12-13T18:30"), utc("2026-12-28T18:30")
        cls.obs_d = obs[obs["observed_at"] < cls.cutoff_d].reset_index(drop=True)
        cls.obs_f = obs[obs["observed_at"] < cutoff_f].reset_index(drop=True)
        cls.manifest_d = {"freeze_id": fw.FREEZE_NAME, "cutoff": {"exclusive_utc": cls.cutoff_d.isoformat()},
                          "content_sha256": ds.freeze.content_sha256(pa.Table.from_pandas(cls.obs_d, preserve_index=False))}
        cls.manifest_f = {"freeze_id": "fresh_week_2026-12-28", "cutoff": {"exclusive_utc": cutoff_f.isoformat()},
                          "observations_per_night": [], "missed_night": {"confirmed": True}}
        # run 4 and run 5 exactly as final.py and run5_text.py prepared them: tuning.prepare on the training freeze
        table_d, _ = ds.build_dataset(cls.obs_d, cls.cutoff_d)
        ages_d = ds.labels.views_at_age(cls.obs_d, cls.cutoff_d)
        fold = fw.final.final_fold(fw.final.split.FREEZE_SPLIT, cls.cutoff_d)
        prepared = fw.final.tuning.prepare(cls.obs_d, table_d, ages_d, fold)
        cls.features_d = tf.text_features(invented_text(sorted(cls.obs_d["video_id"].unique())))
        train, held = h.derana_parts(table_d, cls.cutoff_d)
        train5 = tf.join_text_features(train, cls.features_d)
        held5 = tf.join_text_features(held, cls.features_d)
        cls.run_dirs = {"run4": base / "run4_final", "run5": base / "run5_text"}
        outcomes = list(ds.OUTCOME_COLUMNS)
        sides = {}
        for run, columns, tr, he, bstar_columns in (("run4", fw.BASE, train, held, fw.BSTAR4),
                                                    ("run5", hr5.COLUMNS, train5, held5, fw.BSTAR5)):
            X = h.algorithms.one_column_per_category(h.strategies.design(tr.drop(columns=outcomes), tr.drop(columns=outcomes), columns)[1])
            y = tr[LABEL].to_numpy()
            ptr, phe = prepared.train, prepared.held
            if run == "run5":
                ptr, phe = tf.join_text_features(ptr, cls.features_d), tf.join_text_features(phe, cls.features_d)
            Xb_train, Xb_test = (h.algorithms.one_column_per_category(m) for m in
                                 h.strategies.design(ptr.drop(columns=outcomes), phe.drop(columns=outcomes), bstar_columns))
            entries = [(fw.POOLED_STRATEGY, fw.POOLED, booster(X, y)), (fw.TP_BSTAR, fw.POOLED, booster(Xb_train, y))]
            for channel in cls.model_channels:
                own = (tr["channel_id"] == channel).to_numpy()
                entries.append((fw.SIMILARITY, channel, booster(X, y, seed=1)))
                entries.append((fw.SW_BSTAR, channel, booster(Xb_train, y, seed=2)))
                if channel != cls.model_channels[-1]:  # the last channel has no channel_only model: the fallback
                    entries.append((fw.CHANNEL_ONLY, channel, booster(X[own], y[own])))
            save_models(cls.run_dirs[run], entries)
            models = cls.run_dirs[run] / "models"
            Xb_train.set_index(pd.Index(ptr["video_id"], name="video_id")).to_parquet(models / "inputs_bstar_train.parquet")
            Xb_test.set_index(pd.Index(phe["video_id"], name="video_id")).to_parquet(models / "inputs_bstar_test.parquet")
            base_test = fw.model_inputs(tr, he, columns)
            base_test.to_parquet(models / "inputs_base_test.parquet")
            sides[run] = {"train": tr, "columns": list(base_test.columns)}
        cls.side4 = {**sides["run4"], "profiles": h.strategies.channel_profiles(cls.obs_d, table_d, h.PROFILE_END),
                     "models": {c: None for c in cls.model_channels}}
        cls.side5 = sides["run5"]
        week_ids = cls.obs_f[(cls.obs_f["published_at"] >= fw.PERIOD_START) & (cls.obs_f["published_at"] < fw.PERIOD_END)
                             & cls.obs_f["channel_id"].isin(fw.CHANNELS)]["video_id"].unique()
        cls.text_f = invented_text(sorted(week_ids))
        cls.names = {c: f"Synthetic channel {i}" for i, c in enumerate(cls.model_channels)}
        cls.logs = []
        cls.result = cls.analyse(cls.obs_f)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def analyse(cls, obs_f, run_dirs=None):
        return fw.analyse(cls.obs_d, cls.manifest_d, pa.Table.from_pandas(obs_f, preserve_index=False), cls.manifest_f,
                          cls.text_f, cls.side4, cls.side5, cls.features_d, run_dirs or cls.run_dirs, THRESHOLDS,
                          cls.names, cls.logs.append)

    def test_the_scored_videos_are_the_labelled_fresh_week_videos_on_the_model_channels(self):
        scored = self.result["scored"]
        self.assertTrue(((scored["published_at"] >= fw.PERIOD_START) & (scored["published_at"] < fw.PERIOD_END)).all())
        self.assertEqual(sorted(scored["channel_id"].unique()), sorted(self.model_channels))
        self.assertEqual(self.result["excluded"], {"UCsynOther": 28})
        statuses = self.result["statuses"].set_index("channel_id")
        self.assertEqual(int(statuses["ok"].sum()), len(scored))
        self.assertEqual(self.result["week_videos"], 4 * 28)
        self.assertEqual(self.result["union"]["source"], "fresh export")

    def test_every_model_scores_and_similarity_uses_the_own_channels_saved_model(self):
        scored = self.result["scored"]
        expected = [f"{run}_{s}" for run in ("run4", "run5") for s in
                    (fw.SIMILARITY, fw.POOLED_STRATEGY, fw.CHANNEL_ONLY, fw.TP_BSTAR, fw.SW_BSTAR)] + list(fw.HEURISTICS)
        self.assertEqual(self.result["columns"], expected)
        self.assertEqual(self.result["bstar"], {"run4": None, "run5": None})
        models = fw.load_run_models(self.run_dirs["run4"])
        rows = scored.merge(fw.scored_rows(fw.week_rows(ds.build_dataset(self.obs_f, utc("2026-12-28T18:30"))[0])), on="video_id",
                            suffixes=("", "_table"))
        X = h.model_inputs(self.side4["train"], rows)
        for channel in self.model_channels:
            own = (rows["channel_id"] == channel).to_numpy()
            np.testing.assert_allclose(rows.loc[own, B4], h.predict(models[fw.SIMILARITY][channel], X[own]), atol=1e-7)
        last = self.model_channels[-1]
        rate = self.side4["train"].loc[self.side4["train"]["channel_id"] == last, LABEL].mean()
        np.testing.assert_allclose(scored.loc[scored["channel_id"] == last, C4], rate)
        self.assertEqual(self.result["channel_only"]["run4"][last], "fallback_few_videos")
        np.testing.assert_array_equal(scored["length_rule"], scored.merge(rows[["video_id", "duration_seconds"]], on="video_id")["duration_seconds"])

    def test_rules_offsets_and_checks_are_computed(self):
        result, scored = self.result["evaluation"], self.result["scored"]
        self.assertEqual(result["counted"], sorted(self.model_channels))
        for rule in fw.RULES:
            self.assertEqual(result["rules"][rule]["channels"], 3)
            self.assertTrue(np.isfinite(result["rules"][rule]["low"]))
        offsets = self.result["checks"]["offsets"]
        self.assertGreater(offsets["gap_videos_scored"], 0)
        self.assertEqual(sum(b["gap"] + b["other"] for b in offsets["bands"]), len(scored))
        self.assertTrue((scored.loc[~scored["gap"], "offset_hours"].abs() <= 12).all())
        self.assertEqual(self.result["checks"]["first_observations"]["after_day_1"], 0)
        consistency = self.result["checks"]["consistency"]
        self.assertTrue(consistency["training_slice"]["content_equal_to_freeze"])
        self.assertEqual(consistency["training_slice"]["rows_differing_by_column"], {})
        self.assertEqual((consistency["test_week_inputs"]["videos_missing"], consistency["test_week_inputs"]["videos_differing"]), (0, 0))

    def test_no_text_is_logged_or_written(self):
        files = fw.output_files(self.result, self.names, {"plan": "plan"})
        for text in [*self.logs, *files.values()]:
            self.assertNotIn("Invented title", text)
            self.assertNotIn("line one", text)
        for name, text in files.items():
            if name != fw.KEY_FILE:
                self.assertNotRegex(text, r"vid\dx\d{5}", name)

    def test_a_missing_freeze_row_builds_the_union(self):
        keep = self.obs_f.index != self.obs_f.index[(self.obs_f["observed_at"] < fw.SPLIT_AT).to_numpy()][5]
        result = self.analyse(self.obs_f[keep].reset_index(drop=True))
        self.assertEqual((result["union"]["source"], result["union"]["missing_rows"]), ("union", 1))
        self.assertEqual(result["checks"]["consistency"]["training_slice"]["content_equal_to_freeze"], False)
        pd.testing.assert_frame_equal(result["scored"], self.result["scored"])  # the union restores the purged row

    def test_other_saved_bstar_inputs_leave_the_bstar_rows_out_with_the_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            run5 = Path(tmp) / "run5_text"
            shutil.copytree(self.run_dirs["run5"], run5)
            saved = pd.read_parquet(run5 / "models/inputs_bstar_test.parquet")
            saved.iloc[0, saved.columns.get_loc("b_star")] += 0.5
            saved.to_parquet(run5 / "models/inputs_bstar_test.parquet")
            result = self.analyse(self.obs_f, {"run4": self.run_dirs["run4"], "run5": run5})
        self.assertIsNone(result["bstar"]["run4"])
        self.assertEqual(result["bstar"]["run5"], "the B* inputs rebuilt for the saved test rows differ from the saved ones: "
                                                  "1 videos differ in 1 columns")
        self.assertNotIn("run5_similarity_weighted_bstar", result["columns"])
        self.assertIn("run4_similarity_weighted_bstar", result["columns"])


# Output and write-once ----------------------------------------------------------------------------

class OutputTests(unittest.TestCase):
    def test_the_files_summary_and_json(self):
        result, names = fake_result()
        files = fw.output_files(result, names, {"plan": "docs/component_1_fresh_week_plan.md", "training_content_sha256": "d" * 64})
        self.assertEqual(sorted(files), ["channels.csv", "checks.json", "classification.csv", "metrics.csv",
                                         "predictions.csv", "run.json", "summary.md"])
        summary = files["summary.md"]
        for phrase in ("R1", "Run 4 holds on a fresh week (primary)", "Text-style features help on a fresh week",
                       "not corrected for multiple comparisons", "Synthetic channel A", "Sensitivity check", "UCsynOther",
                       "run5: left out, the columns differ", "Missed night confirmed by the export: yes"):
            self.assertIn(phrase, summary)
        run = json.loads(files["run.json"])
        self.assertEqual(run["rules"], result["evaluation"]["decisions"])
        self.assertEqual((run["replicates"], run["seed"], run["min_channel_rows"], run["primary_rule"]), (5000, 42, 10, "R1"))
        checks = json.loads(files["checks.json"])
        self.assertEqual(checks["offsets"]["bands"][0]["band"], "0-6 h")
        for name, text in files.items():
            if name != fw.KEY_FILE:
                self.assertNotRegex(text, r"vid[ABC]\d{4}", name)
        self.assertIn("vidA0000", files[fw.KEY_FILE])

    def test_an_undefined_interval_is_written_as_null_and_n_a(self):
        result, names = fake_result(scored_frame(sizes=(("UCsynA", 9),)))
        files = fw.output_files(result, names, {})
        self.assertIsNone(json.loads(files["run.json"])["intervals"]["R1"]["low"])
        self.assertIn("n/a", files["summary.md"])

    def test_written_once_whole_and_never_into_the_saved_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            run4, run5, out = folder / "run4_final", folder / "run5_text", folder / "fresh_week"
            run4.mkdir()
            run5.mkdir()
            (folder / ".fresh_week.partial").mkdir()  # left by an earlier stop: replaced
            (folder / ".fresh_week.partial" / "old.txt").write_text("x")
            fw.write_once(out, (run4, run5), {"a.txt": "one\n", "b.csv": "x,y\r\n"})
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["a.txt", "b.csv"])
            self.assertEqual((out / "b.csv").read_bytes(), b"x,y\r\n")
            self.assertFalse((folder / ".fresh_week.partial").exists())
            with self.assertRaisesRegex(fw.FreshWeekError, "scored once"):
                fw.write_once(out, (run4, run5), {"a.txt": "two\n"})
            self.assertEqual((out / "a.txt").read_text(), "one\n")
            for inside in (run4 / "fresh_week", run5, folder):
                with self.subTest(inside=inside.name), self.assertRaisesRegex(fw.FreshWeekError, "must not write into"):
                    fw.write_once(inside, (run4, run5), {"a.txt": "x"})


# main(): refusals in order, dry run, write once -----------------------------------------------------

class MainTests(unittest.TestCase):
    CHECKS = ["freeze", "run 4 derana", "derana text", "run 5 derana"]
    FRESH = ["export verified", "fresh text", "analyse"]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.results = base / "results"
        folder = self.results / "modeling" / fw.FREEZE_NAME
        self.run4, self.run5, self.out = folder / "run4_final", folder / "run5_text", folder / "fresh_week"
        synthetic_run(self.run4)
        synthetic_run(self.run5, files=("traditional_pooled__all_channels.json", "similarity_weighted__UCsynA.json",
                                        "channel_only__UCsynA.json"))
        for run_dir, threshold in ((self.run4, 0.4321390986442566), (self.run5, fw.RUN5_THRESHOLD)):
            pd.DataFrame({"strategy": ["channel_only", fw.SIMILARITY], "threshold": [0.2, threshold]}).to_csv(
                run_dir / "classification_metrics.csv", index=False)
        (self.run4 / "run.json").write_text(json.dumps({"content_sha256": "d" * 64}), encoding="utf-8")
        (self.run5 / "run.json").write_text(json.dumps({"content_sha256": "d" * 64, "text_file": {"content_sha256": "t" * 64}}),
                                            encoding="utf-8")
        self.plan = base / "plan.md"
        self.plan.write_text(plan_with_tables([(fw.RUN4, self.run4), (fw.RUN5, self.run5)]), encoding="utf-8")
        self.fresh_dir, self.text_dir = self.results / "fresh_week_2026-12-28", base / "text"
        self.fresh_dir.mkdir()
        self.text_dir.mkdir()
        self.manifest_f = {"freeze_id": "fresh_week_2026-12-28", "content_sha256": "a" * 64, "files": {"parquet_sha256": "b" * 64},
                           "cutoff": {"exclusive_utc": "2026-12-28T18:30:00+00:00"}}
        self.text_manifest = {"files": {"parquet": "derana_fresh_week_text_2027-01-02.parquet", "parquet_sha256": "p" * 64},
                              "content_sha256": "c" * 64}
        (self.fresh_dir / "manifest.json").write_text(json.dumps(self.manifest_f), encoding="utf-8")
        (self.text_dir / fw.text_backfill.FRESH_MANIFEST_NAME).write_text(json.dumps(self.text_manifest), encoding="utf-8")
        self.doc = base / "model_data.md"
        self.doc.write_text("\n".join(["a" * 64, "b" * 64, "p" * 64, "c" * 64]), encoding="utf-8")
        self.manifest_d = {"freeze_id": fw.FREEZE_NAME, "content_sha256": "d" * 64, "rows": 100,
                           "cutoff": {"exclusive_utc": "2026-12-13T18:30:00+00:00"}}
        self.result, _ = fake_result()
        self.calls, self.fail = [], {}
        fakes = {
            (fw, "PLAN"): self.plan, (fw, "MODEL_DOC"): self.doc, (fw, "FRESH_DIR"): self.fresh_dir, (fw, "TEXT_DIR"): self.text_dir,
            (ds.freeze, "RESULTS"): self.results,
            (ds.freeze, "load_frozen"): self.step("freeze", (pd.DataFrame(), self.manifest_d)),
            (h, "derana_side"): self.step("run 4 derana", {"test_videos": 634, "columns": ["c"] * 22, "models": {"UCsynA": 0}}),
            (tf, "load_derana_text"): self.step("derana text", ("table", {"content_sha256": "t" * 64}, {"content_sha256": "d" * 64})),
            (tf, "text_features"): lambda table: "features",
            (hr5, "run5_derana_side"): self.step("run 5 derana", {"reproduced": 1902, "columns": ["c"] * 42}),
            (fw.fresh_week_freeze, "verify_export"): self.step("export verified", (self.manifest_f, pa.table({"x": [1]}))),
            (tf, "load_fresh_week_text"): self.step("fresh text", ("text", self.text_manifest, {"content_sha256": "a" * 64})),
            (fw, "analyse"): self.step("analyse", self.result),
            (ds, "channel_names"): lambda: {"UCsynA": "Synthetic channel A"},
        }
        for (module, name), value in fakes.items():
            patcher = patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def step(self, name, value):
        def fake(*args, **kwargs):
            self.calls.append(name)
            if name in self.fail:
                raise self.fail[name]
            return value
        return fake

    def run_main(self, *argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = fw.main(list(argv), log=lambda text: None)
        return code, stdout.getvalue(), stderr.getvalue()

    def assert_nothing_written(self):
        self.assertFalse(self.out.exists())
        self.assertFalse(self.out.with_name(".fresh_week.partial").exists())

    def test_the_dry_run_runs_refusals_1_to_6_reads_no_fresh_week_file_and_writes_nothing(self):
        for path in (self.fresh_dir / "manifest.json", self.text_dir / fw.text_backfill.FRESH_MANIFEST_NAME):
            path.unlink()
            path.mkdir()  # a folder: any attempt to read it as a file fails
        self.doc.write_text("", encoding="utf-8")  # refusal 7 would refuse: the dry run does not reach it
        before = sorted(p.name for p in self.run4.parent.iterdir())
        code, out, err = self.run_main("--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.calls, self.CHECKS)
        self.assertIn("dry run: refusals 1 to 6 passed; no fresh-week file was read; nothing was written", out)
        self.assertIn("run 4 3 files and run 5 4 files equal to the plan", out)
        self.assertIn("run 4 0.432139, run 5 0.372174", out)
        self.assertIn("not written yet", out)
        self.assertEqual(sorted(p.name for p in self.run4.parent.iterdir()), before)
        for path in (self.fresh_dir / "manifest.json", self.text_dir / fw.text_backfill.FRESH_MANIFEST_NAME):
            self.assertEqual(list(path.iterdir()), [])

    def test_the_run_passes_every_refusal_scores_once_and_writes_once(self):
        code, out, err = self.run_main()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.calls, [*self.CHECKS, *self.FRESH])
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["channels.csv", "checks.json", "classification.csv",
                                                                      "metrics.csv", "predictions.csv", "run.json", "summary.md"])
        run = json.loads((self.out / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((run["fresh_export_content_sha256"], run["fresh_text"]["content_sha256"]), ("a" * 64, "c" * 64))
        self.assertEqual((run["training_content_sha256"], run["model_files_checked"]), ("d" * 64, {"run4": 3, "run5": 4}))
        self.assertEqual(run["plan_sha256"], ds.freeze.file_sha256(self.plan))
        self.assertIn("Run 4 holds on a fresh week (primary)", out)
        self.calls.clear()
        code, _, err = self.run_main()
        self.assertEqual((code, self.calls), (2, []))
        self.assertIn("scored once", err)
        code, out, _ = self.run_main("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("exists, so the real run would refuse", out)

    def test_refusals_1_to_4_stop_before_run_4_is_reproduced(self):
        def rewrite(path, **changes):
            data = json.loads(path.read_text(encoding="utf-8"))
            data.update(changes)
            path.write_text(json.dumps(data), encoding="utf-8")
        cases = {
            "Pre-registered rules": (lambda: self.plan.write_text(fw.FROZEN_SECTION, encoding="utf-8"), []),
            "run 5 models/similarity_weighted__UCsynA.json does not have the SHA-256": (
                lambda: (self.run5 / "models/similarity_weighted__UCsynA.json").write_text("changed"), []),
            "run 4 models/index.csv does not have": (lambda: (self.run4 / "models/index.csv").write_text("x"), []),
            "run 4 threshold is not the recorded": (lambda: pd.DataFrame({"strategy": [fw.SIMILARITY], "threshold": [0.4321]}).to_csv(
                self.run4 / "classification_metrics.csv", index=False), []),
            "run 5 threshold is not the recorded": (lambda: pd.DataFrame({"strategy": [fw.SIMILARITY], "threshold": [0.38]}).to_csv(
                self.run5 / "classification_metrics.csv", index=False), []),
            "the training freeze is not freeze_2026-12-13": (lambda: self.manifest_d.update(freeze_id="freeze_other"), ["freeze"]),
            "run 4 was made on another freeze": (lambda: rewrite(self.run4 / "run.json", content_sha256="x"), ["freeze"]),
            "run 5 was made on another freeze": (lambda: rewrite(self.run5 / "run.json", content_sha256="x"), ["freeze"]),
        }
        for message, (break_it, calls) in cases.items():
            for argv in ((), ("--dry-run",)):
                with self.subTest(message=message, argv=argv):
                    self.setUp()
                    break_it()
                    code, _, err = self.run_main(*argv)
                    self.assertEqual(code, 2)
                    self.assertIn(message, err)
                    self.assertEqual(self.calls, calls)
                    self.assert_nothing_written()

    def test_refusals_5_and_6_stop_before_any_fresh_week_file(self):
        cases = {
            "run 4 derana": (h.HoldoutError("the saved similarity_weighted models do not reproduce"), self.CHECKS[:2]),
            "run 5 derana": (hr5.HoldoutRun5Error("the run 5 Derana similarity differs"), self.CHECKS),
            "derana text": (tf.TextError("Parquet content does not match the manifest"), self.CHECKS[:3]),
        }
        for step, (error, calls) in cases.items():
            with self.subTest(step=step):
                self.setUp()
                self.fail = {step: error}
                code, _, err = self.run_main()
                self.assertEqual(code, 2)
                self.assertIn(str(error), err)
                self.assertEqual(self.calls, calls)
                self.assert_nothing_written()
        for message, text in {"made for another freeze": ("t" * 64, "x" * 64), "another Derana text file": ("x" * 64, "d" * 64)}.items():
            with self.subTest(message=message):
                self.setUp()
                patcher = patch.object(tf, "load_derana_text", self.step("derana text", ("table", {"content_sha256": text[0]},
                                                                                         {"content_sha256": text[1]})))
                with patcher:
                    code, _, err = self.run_main()
                self.assertEqual((code, self.calls), (2, self.CHECKS[:3]))
                self.assertIn(message, err)

    def test_refusal_7_needs_the_recorded_hashes_before_reading_and_both_files_verified(self):
        for missing in ("a" * 64, "b" * 64, "p" * 64, "c" * 64):
            with self.subTest(missing=missing[0]):
                self.setUp()
                self.doc.write_text("\n".join(x for x in ("a" * 64, "b" * 64, "p" * 64, "c" * 64) if x != missing), encoding="utf-8")
                code, _, err = self.run_main()
                self.assertEqual(code, 2)
                self.assertIn("not recorded in docs/component_1_model_data.md", err)
                self.assertEqual(self.calls, self.CHECKS)
                self.assert_nothing_written()
        self.setUp()
        (self.text_dir / fw.text_backfill.FRESH_MANIFEST_NAME).unlink()
        code, _, err = self.run_main()
        self.assertEqual((code, self.calls), (2, self.CHECKS))
        self.assertIn("there is no derana_fresh_week_text_2027-01-02.manifest.json", err)
        cases = {"export verified": fw.fresh_week_freeze.FreezeError("Parquet content does not match the manifest"),
                 "fresh text": tf.TextError("the text file's selection rule is not the fresh-week selection"),
                 "analyse": fw.FreshWeekError("no scored video in the fresh week")}
        for step, error in cases.items():
            with self.subTest(step=step):
                self.setUp()
                self.fail = {step: error}
                code, _, err = self.run_main()
                self.assertEqual(code, 2)
                self.assertIn(str(error), err)
                self.assertEqual(self.calls, [*self.CHECKS, *self.FRESH[: self.FRESH.index(step) + 1]])
                self.assert_nothing_written()
        self.setUp()
        with patch.object(tf, "load_fresh_week_text", self.step("fresh text", ("text", self.text_manifest, {"content_sha256": "x" * 64}))):
            code, _, err = self.run_main()
        self.assertEqual((code, self.calls), (2, [*self.CHECKS, "export verified", "fresh text"]))
        self.assertIn("made for another export", err)
        self.assert_nothing_written()

    def test_an_existing_result_is_refused_before_anything_is_read(self):
        self.out.mkdir()
        code, _, err = self.run_main()
        self.assertEqual((code, self.calls), (2, []))
        self.assertIn("scored once", err)


if __name__ == "__main__":
    unittest.main()
