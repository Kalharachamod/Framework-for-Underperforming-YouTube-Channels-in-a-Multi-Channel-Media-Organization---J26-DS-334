"""Tests for the forward-in-time link test. TEST DATA: the synthetic snapshot of test_evaluation.py and
invented comments; never real data."""

import numpy as np
import pandas as pd
import pytest

from research.component_3.evaluation import forward_links as fl
from research.component_3.evaluation import scenario as sc
from research.component_3.evaluation import significance as sg
from tests.component_3.test_evaluation import sid, ticking  # noqa: F401  (fixtures)
from tests.component_3.test_trust_experiments import TINY, base  # noqa: F401  (fixtures)

T0 = pd.Timestamp("2026-11-01T00:00:00Z")


def frame(rows):
    """rows: (account, channel, hours after T0)."""
    return pd.DataFrame([{"comment_id": f"k{i}", "author_channel_id": a, "channel_id": c, "video_id": f"v{c}",
                          "published_at": T0 + pd.Timedelta(hours=h)} for i, (a, c, h) in enumerate(rows)])


def test_cutoff_is_the_next_midnight_after_the_quantile():
    c = frame([("a", "A", h) for h in (1, 30, 50, 70, 95)])
    assert fl.cutoff(c, 0.5) == pd.Timestamp("2026-11-04T00:00:00Z")
    assert fl.cutoff(frame([("a", "A", 0)] * 3), 0.5) == T0       # exactly midnight stays


def test_new_links_need_a_commenter_known_before_and_a_channel_they_had_not_used():
    c = frame([("a", "A", 1), ("a", "A", 50), ("a", "B", 51), ("a", "C", 52), ("a", "C", 53),
               ("b", "B", 50), ("c", "A", 1), ("c", "A", 60), (None, "D", 60)])
    train, links = fl.new_links(c, T0 + pd.Timedelta(hours=24))
    assert len(train) == 2 and (train["published_at"] < T0 + pd.Timedelta(hours=24)).all()
    assert list(zip(links["author_channel_id"], links["channel_id"])) == [("a", "B"), ("a", "C")]


def test_queries_drop_the_other_new_channels_and_the_excluded_ones():
    channels = [f"channel:{x}" for x in "ABCD"]
    score = pd.DataFrame([[0, 9, 5, 1], [9, 0, 1, 1], [5, 1, 0, 1], [1, 1, 1, 0]], index=channels, columns=channels, dtype=float)
    train = frame([("a", "A", 1)])
    links = pd.DataFrame({"author_channel_id": ["a", "a"], "channel_id": ["B", "C"]})
    q = fl.queries(train, links, {"m": score}, (1,)).set_index("query")
    assert q.loc[0, "mrr"] == 1 and q.loc[1, "mrr"] == 1          # C competes only with D once B is removed
    assert q.loc[0, "auc"] == 1
    s1 = fl.queries(train, links, {"m": score}, (1,), exclude={"B"})
    assert list(s1["query"]) == [1]


def test_variants_follow_their_formulas():
    t = pd.DataFrame({"source_channel_id": ["channel:A", "channel:B"], "destination_channel_id": ["channel:B", "channel:A"],
                      "normalized_diffusion": [1.0, 0.0], "normalized_topic_similarity": [0.0, 1.0],
                      "topic_coverage_confidence": [1.0, 0.5], "shared_commenters": [6.0, 6.0]})
    v = fl.variants(t, {("channel:A", "channel:B"): 3.0, ("channel:B", "channel:A"): 3.0})
    assert v["bridge_ppr_only"].tolist() == pytest.approx([6 / 9, 0])
    assert v["bridge_topic_quarter"].tolist() == pytest.approx([0.75 * 6 / 9, 0.25 * 6 / 9 * 0.5])
    assert v["bridge_k20"].tolist() == pytest.approx([0.5 * 6 / 26, 0.5 * 6 / 26 * 0.5])
    assert v["bridge_size_corrected"].tolist() == pytest.approx([0.5 * 0.5, 0.5 * 0.5 * 0.5])
    assert "bridge_size_corrected" not in fl.variants(t)


def test_forward_run_uses_only_earlier_data(base, monkeypatch):  # noqa: F811
    c = base.frames["comments"]
    late, early = c["published_at"].max() + pd.Timedelta(days=5), len(c)
    moves = []                                   # every early commenter also comments on one channel new to them
    for who, g in c.groupby("author_channel_id"):
        video = c.loc[~c["channel_id"].isin(set(g["channel_id"])), ["video_id", "channel_id"]].head(1)
        if len(video):
            row = c.loc[[g.index[0]]].copy()               # a copy keeps every column's type
            row["comment_id"], row["video_id"], row["channel_id"] = f"new-{who}", video.iloc[0, 0], video.iloc[0, 1]
            row["published_at"] = late
            moves.append(row)
    c = pd.concat([c, *moves], ignore_index=True)
    base.frames["comments"] = c
    cfg = fl.ForwardConfig(quantile=0.9 * early / len(c), bootstrap=50)      # the cut-off falls before the moves
    t = fl.cutoff(c, cfg.quantile)
    assert t < late
    seen = []
    real = sc.score_comments
    monkeypatch.setattr(sc, "score_comments", lambda b, comments, *a, **k: seen.append(comments) or real(b, comments, *a, **k))
    tables, meta = fl.run(base, cfg, m2v_config=TINY,
                          significance=sg.SignificanceConfig(samples=19, burn_in_sweeps=2))
    assert (seen[0]["published_at"] < t).all()
    assert meta["cutoff"] == t.isoformat() and meta["new_links"] > 0
    s = tables["forward_summary"].set_index("method")
    assert {*sc.METHODS, *fl.VARIANTS, "popularity", "recent_activity"} == set(s.index)
    assert s.loc[fl.BRIDGE, "bridge_minus_method_mrr"] == 0 and s["auc"].between(0, 1).all()
    assert (s["queries"] == meta["new_links"]).all()
    assert set(tables["forward_summary_s1"]["method"]) == set(s.index) or meta["s1_queries"] == 0


def test_variant_checks_score_every_variant(base):  # noqa: F811
    from research.component_3.evaluation import bot_injection as bi
    from research.component_3.evaluation import link_prediction as lp
    from research.component_3.evaluation import variant_checks as vc

    channels = sorted(base.frames["channels"]["channel_id"])
    sig = sg.SignificanceConfig(samples=9, burn_in_sweeps=1)
    picks = vc.top_picks(base, channels, sig)
    assert list(picks["method"]) == list(vc.NAMES)
    assert (picks["top_pick_significant"] <= picks["sources_with_a_bridge"]).all()
    a = vc.attacks(base, channels, sig, bi.InjectionConfig(bot_counts=(4,), bot_shares=(), targets=1, min_commenters=1,
                                                           single_account_comments=12))
    assert set(a["method"]) == set(vc.NAMES) and len(a) == len(vc.NAMES) * 3 * 2
    assert a["rank_after"].between(1, len(channels) - 1).all()


def test_variant_checks_on_hidden_links(base):  # noqa: F811
    from research.component_3.evaluation import link_prediction as lp
    from research.component_3.evaluation import variant_checks as vc

    out = vc.hidden_links(base, sorted(base.frames["channels"]["channel_id"]), sg.SignificanceConfig(samples=9, burn_in_sweeps=1),
                          lp.LinkConfig(folds=3, tuning_folds=1, bootstrap=20)).set_index("method")
    assert set(out.index) == set(vc.NAMES) and out.loc[vc.BRIDGE, "minus_bridge_mrr"] == 0
    assert out["auc"].between(0, 1).all()
