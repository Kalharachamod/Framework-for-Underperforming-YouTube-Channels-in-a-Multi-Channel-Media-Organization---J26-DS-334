"""The view filter and the injection test on synthetic data only. No DB, network, frozen data or results files."""
import importlib.util
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


robustness = load("c1_robustness", Path(__file__).resolve().parents[2] / "research/component_1/modeling/robustness.py")
helpers = load("c1_modeling_tests", Path(__file__).with_name("test_c1_modeling.py"))
view_filter, dataset, split, syn = robustness.view_filter, robustness.dataset, robustness.split, helpers.syn
LABEL = dataset.LABEL
NIGHT = timedelta(days=1)
T0 = syn.FIRST_NIGHT
TRAIN_END, KNOWN = pd.Timestamp(T0 + 20 * NIGHT), pd.Timestamp(T0 + 28 * NIGHT)


def video(name, views, channel="UCa", first=0, step=1, published=None):
    """One snapshot per night (or every `step` nights) with these view counts, published at the first one."""
    times = [T0 + (first + i * step) * NIGHT for i in range(len(views))]
    published = times[0] - timedelta(hours=5) if published is None else published
    return syn.video_rows(name, channel, published, times, dict(zip(times, views)))


def counts(growths, start=999.0):
    """View counts whose log10(1 + v) grows by these steps."""
    return list(10 ** (np.log10(1 + start) + np.r_[0, np.cumsum(growths)]) - 1)


# 24 training pairs with growth 0.01 to 0.04: Q1 0.01, Q3 0.04, so the limit is 0.04 + 3 * 0.03 = 0.13
BACKGROUND = video("base", counts([0.01, 0.04] * 12))


class FilterRuleTests(unittest.TestCase):
    def flags(self, *videos):
        return view_filter.flag_videos(syn.frame([*BACKGROUND, *sum(videos, [])]), TRAIN_END, KNOWN)

    def test_growth_above_the_limit_is_a_spike(self):
        late = {"first": 21}  # published after the training period: the limit stays that of BACKGROUND
        got = self.flags(video("below", counts([0.12, 0.129]), **late), video("above", counts([0.02, 0.131]), **late))
        self.assertAlmostEqual(got.at["below", "limit"], 0.13, places=6)
        self.assertEqual(got["flagged"].to_dict(), {"base": False, "below": False, "above": True})
        self.assertEqual(got["spike"].to_dict(), got["flagged"].to_dict())
        self.assertAlmostEqual(got.at["above", "first_flag_age"], 2 + 5 / 24)

    def test_any_fall_in_views_is_flagged_and_no_change_is_not(self):
        got = self.flags(video("falls", [1000, 1010, 1009], first=21), video("flat", [1000, 1000, 1000], first=21))
        self.assertEqual(got["drop"].to_dict(), {"base": False, "falls": True, "flat": False})
        self.assertTrue(got.at["falls", "flagged"] and not got.at["falls", "spike"])

    def test_only_consecutive_nights_are_compared(self):
        weekly = video("weekly", [100, 100_000, 50], first=3, step=7)
        one_missing = video("missing", [100, 100_000], first=21, step=2)
        got = self.flags(weekly, one_missing)
        self.assertEqual(list(got.index), ["base"])  # no nightly pair, so nothing to judge

    def test_limits_use_training_videos_and_snapshots_before_the_test_start_only(self):
        before = view_filter.growth_limits(view_filter.nightly_growth(syn.frame(BACKGROUND)), TRAIN_END, KNOWN)
        later_video = video("later", counts([2.0] * 30), first=21)
        later_snapshots = video("old", counts([0.04, 0.01] * 2 + [3.0] * 10), first=24, published=T0)
        obs = syn.frame([*BACKGROUND, *later_video, *[r for r in later_snapshots if r[3] >= KNOWN]])
        after = view_filter.growth_limits(view_filter.nightly_growth(obs), TRAIN_END, KNOWN)
        pd.testing.assert_series_equal(before[0], after[0])
        self.assertEqual(before[1], after[1])

    def test_a_channel_has_its_own_limit_and_few_pairs_take_the_overall_one(self):
        calm = video("calm", counts([0.001, 0.002] * 12), channel="UCcalm")
        few = video("few", counts([0.05] * 3), channel="UCfew")
        got = self.flags(calm, few, video("calm_new", counts([0.01]), channel="UCcalm", first=21))
        self.assertTrue(got.at["calm_new", "spike"])  # normal for UCa, not for UCcalm
        pairs = view_filter.nightly_growth(syn.frame([*BACKGROUND, *calm, *few]))
        q1, q3 = np.percentile(pairs["growth"], [25, 75])
        self.assertAlmostEqual(got.at["few", "limit"], q3 + 3 * (q3 - q1))

    def test_a_flagged_video_loses_its_label_and_leaves_the_baselines_but_not_the_catalogue(self):
        obs = helpers.observations()
        table, _ = dataset.build_dataset(obs, syn.CUTOFF)
        video_id = table.loc[table[LABEL].notna(), "video_id"].iloc[10]
        got, _ = dataset.build_dataset(view_filter.without_views(obs, [video_id]), syn.CUTOFF)
        missing, _ = dataset.build_dataset(obs[obs["video_id"] != video_id], syn.CUTOFF)
        self.assertEqual(got.loc[got["video_id"] == video_id, dataset.STATUS].item(), "no_snapshot")
        others = got[got["video_id"] != video_id].reset_index(drop=True)
        self.assertTrue(table["video_id"].equals(got["video_id"]))
        for a in (7, 14, 30):  # baselines as if the video had never been seen
            pd.testing.assert_frame_equal(others[[f"baseline_{a}", f"n_prior_{a}"]], missing[[f"baseline_{a}", f"n_prior_{a}"]])
        pd.testing.assert_series_equal(got["days_since_previous_upload"], table["days_since_previous_upload"])


def aged(name, growths, channel="UCa", first=0, start=999.0):
    """A video whose nth growth is the one of night n + 1 (its first snapshot is 5 hours after publication)."""
    return video(name, counts(growths, start), channel, first)


def group(channel, growths_by_night, n=20, first=0):
    """n training videos whose growth in each night is spread evenly between the two given values."""
    share = np.linspace(0, 1, n)
    return sum((aged(f"{channel}-{i:02d}", [a + (b - a) * share[i] for a, b in growths_by_night], channel, first)
                for i in range(n)), [])


class FilterRuleV2Tests(unittest.TestCase):
    # night 2: 0.20 to 0.28, quartiles 0.22 and 0.26, limit 0.26 + 3 * 0.04 = 0.38
    # night 3: 0.00 to 0.04, quartiles 0.01 and 0.03, limit 0.03 + 3 * 0.02 = 0.09
    NORMAL = ((0.20, 0.28), (0.00, 0.04))

    def flags(self, *videos):
        return view_filter.flag_videos_v2(syn.frame(sum(videos, [])), TRAIN_END, KNOWN)

    def test_a_video_is_compared_with_videos_of_the_same_age(self):
        new = {"first": 21}  # published after the training period
        got = self.flags(group("UCa", self.NORMAL), aged("fast_start", [0.37, 0.02], **new), aged("late_jump", [0.24, 0.10], **new),
                         aged("big_start", [0.39, 0.02], **new), aged("normal", [0.24, 0.08], **new))
        new = got.loc[["fast_start", "late_jump", "big_start", "normal"]]
        self.assertEqual(new["flagged"].to_dict(), {"fast_start": False, "late_jump": True, "big_start": True, "normal": False})
        self.assertEqual(new["first_flag_age"].round(3).dropna().to_dict(), {"late_jump": 2.208, "big_start": 1.208})
        self.assertFalse(got.drop(index=new.index)["flagged"].any())  # a normal fast start is not a spike

    def test_limits_by_hand(self):
        own, overall = view_filter.age_limits(view_filter.nightly_growth(syn.frame(group("UCa", self.NORMAL))), TRAIN_END, KNOWN)
        self.assertEqual(list(own.index), [("UCa", 2.0), ("UCa", 3.0)])
        np.testing.assert_allclose(own, [0.38, 0.09], atol=1e-9)
        np.testing.assert_allclose(overall, own)

    def test_fewer_than_twenty_videos_at_an_age_fall_back_to_all_channels(self):
        big, calm = group("UCa", self.NORMAL, n=40), ((0.00, 0.01), (0.00, 0.01))
        new = aged("calm_new", [0.10, 0.0], "UCcalm", first=21)  # far above normal for UCcalm, not for all channels
        self.assertTrue(self.flags(big, group("UCcalm", calm, n=20), new).at["calm_new", "spike"])
        self.assertFalse(self.flags(big, group("UCcalm", calm, n=19), new).at["calm_new", "spike"])

    def test_the_fallback_is_decided_for_each_age(self):
        short_lived = group("UCcalm", ((0.00, 0.01),), n=15)  # 15 more videos, but only at night 2
        calm = [r for r in group("UCcalm", ((0.00, 0.01), (0.00, 0.01)), n=10)]
        short_lived = [(f"short-{r[0]}", *r[1:]) for r in short_lived]
        pairs = view_filter.nightly_growth(syn.frame([*group("UCa", self.NORMAL), *calm, *short_lived]))
        own, _ = view_filter.age_limits(pairs, TRAIN_END, KNOWN)
        self.assertEqual(list(own.index), [("UCa", 2.0), ("UCa", 3.0), ("UCcalm", 2.0)])

    def test_only_falls_of_more_than_one_percent_are_flagged(self):
        cases = {"same": 10_000, "one_less": 9_999, "one_percent": 9_900, "more": 9_899}
        got = self.flags(group("UCa", self.NORMAL), *(video(n, [10_000, v], first=21) for n, v in cases.items()))
        self.assertEqual(got.loc[list(cases), "flagged"].to_dict(),
                         {"same": False, "one_less": False, "one_percent": False, "more": True})
        self.assertTrue(got.at["more", "drop"] and not got.at["more", "spike"])

    def test_spikes_are_checked_to_night_thirty_and_falls_at_any_age(self):
        base = group("UCa", self.NORMAL)
        flat = [0.0] * 40
        old = {"published": T0 - timedelta(days=27, hours=5)}  # its first snapshot is in night 28
        training = sum((video(f"old-{i}", counts(flat), **old) for i in range(20)), [])
        at_30, at_31 = [0, 1.0, 0, 0], [0, 0, 1.0, 0]
        got = self.flags(base, training, video("jump_30", counts(at_30), **old), video("jump_31", counts(at_31), **old),
                         video("fall_31", [5000, 5000, 5000, 4000], **old))
        self.assertEqual(got.loc[["jump_30", "jump_31", "fall_31"], "flagged"].to_dict(),
                         {"jump_30": True, "jump_31": False, "fall_31": True})

    def test_limits_use_training_videos_and_snapshots_before_the_test_start_only(self):
        base = group("UCa", self.NORMAL)
        later_videos = group("UCa", ((2.0, 3.0), (2.0, 3.0)), n=30, first=21)
        later_videos = [(f"later-{r[0]}", *r[1:]) for r in later_videos]
        later_nights = [r for r in aged("UCa-old", [0.0] * 9 + [3.0] * 25, first=19) if r[3] >= KNOWN]
        one, two = (view_filter.age_limits(view_filter.nightly_growth(syn.frame(rows)), TRAIN_END, KNOWN)
                    for rows in (base, [*base, *later_videos, *later_nights]))
        pd.testing.assert_series_equal(one[0], two[0])
        pd.testing.assert_series_equal(one[1], two[1])


class InjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = helpers.observations()
        table, _ = dataset.build_dataset(cls.obs, syn.CUTOFF)
        periods = split.choose_split(dataset.labelled(table)["published_at"], dataset.HORIZON)
        cls.fold = robustness.final.final_fold(periods, syn.CUTOFF)
        cls.algorithm = robustness.final.algorithms.Algorithm([{"num_leaves": 7}], helpers.RecordingFit().fit_for)
        cls.chosen = pd.DataFrame([{"algorithm": "stand_in", "strategy": s, "setting": 0} for s in robustness.tuning.COLUMNS]
                                  ).set_index(["algorithm", "strategy"])
        cls.result = robustness.run(cls.obs, syn.CUTOFF, cls.fold, cls.chosen, cls.algorithm, "v2", seeds=(1, 2))
        cls.train = cls.result["data"].train

    def test_only_chosen_videos_change_and_only_from_day_two(self):
        chosen = robustness.choose_videos(self.train["video_id"], seed=1)
        self.assertEqual(len(chosen), round(0.05 * len(self.train)))
        self.assertEqual(len(set(chosen)), len(chosen))
        self.assertTrue(set(chosen) <= set(self.train["video_id"]))
        self.assertEqual(chosen, robustness.choose_videos(self.train["video_id"].sample(frac=1, random_state=0), seed=1))
        self.assertNotEqual(chosen, robustness.choose_videos(self.train["video_id"], seed=2))
        hit = self.obs["video_id"].isin(chosen) & (self.obs["observed_at"] - self.obs["published_at"] >= pd.Timedelta(days=2))
        for factor in (10, 3):
            got = robustness.inject(self.obs, chosen, factor)
            ratio = got["view_count"] / self.obs["view_count"]
            self.assertTrue((ratio[hit] == factor).all() and (ratio[~hit] == 1).all() and hit.any())
            pd.testing.assert_frame_equal(got.drop(columns="view_count"), self.obs.drop(columns="view_count"))

    def test_every_condition_scores_the_same_test_videos_with_clean_labels(self):
        clean = self.result["predictions"]["clean", None].set_index(["strategy", "video_id"])[LABEL]
        self.assertEqual(set(self.result["predictions"]), {("clean", None), ("clean, filter", None), *(
            (f"injected x{f}{c}", s) for f in (10, 3) for c in ("", ", filter") for s in (1, 2))})
        for rows in self.result["predictions"].values():
            pd.testing.assert_series_equal(rows.set_index(["strategy", "video_id"])[LABEL], clean)

    def test_injected_labels_reach_training_and_the_filter_removes_flagged_videos(self):
        metrics = self.result["metrics"].drop_duplicates(["condition", "seed"]).set_index("condition")
        self.assertEqual(metrics.at["clean", "labels_changed"], 0)
        self.assertTrue((metrics.loc["injected x10", "labels_changed"] > 0).all())
        for column in ("injected_left", "train_videos"):
            filtered, injected = (metrics.loc[c, column].to_numpy() for c in ("injected x10, filter", "injected x10"))
            self.assertTrue((filtered < injected).all(), column)
        for rule in view_filter.RULES:
            changed, flags = robustness.apply_filter(self.obs, self.fold, rule)
            _, data = robustness.prepare(changed, syn.CUTOFF, self.fold)
            self.assertFalse(set(data.train["video_id"]) & set(flags.index[flags["flagged"]]))

    def test_the_filter_does_not_look_past_the_test_start(self):
        changed = self.obs.copy()
        late = changed["observed_at"] >= self.fold.start
        changed.loc[late, "view_count"] = changed.loc[late, "view_count"] * 1000
        for rule in view_filter.RULES:
            one, two = (robustness.apply_filter(o, self.fold, rule)[1] for o in (self.obs, changed))
            pd.testing.assert_frame_equal(one, two)
            self.assertTrue((one["published_at"] < self.fold.start).all())

    def test_results_are_written(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "robustness"
            robustness.write_results(self.result, out, {"UCsynA": "Synthetic | A"})
            self.assertEqual({p.name for p in out.iterdir()}, {"metrics.csv", "filter_on_training_data.csv", "predictions.csv",
                                                               "real_videos_flags.csv", "robustness.png", "summary.md"})
            text = (out / "summary.md").read_text(encoding="utf-8")
        for expected in ("the final result stays run 4", "Synthetic \\| A", "All channels", "injected x3, filter", "second attempt"):
            self.assertIn(expected, text)


if __name__ == "__main__":
    unittest.main()
