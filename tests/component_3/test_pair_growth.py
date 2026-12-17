"""Tests for the pre-registered pair-growth test. TEST DATA: the synthetic snapshot of test_evaluation.py and
invented comments; never real data."""

import numpy as np
import pandas as pd
import pytest

from research.component_3.evaluation import forward_links as fl
from research.component_3.evaluation import pair_growth as pg
from tests.component_3.test_evaluation import sid, ticking  # noqa: F401  (fixtures)
from tests.component_3.test_trust_experiments import TINY, base  # noqa: F401  (fixtures)

T0 = pd.Timestamp("2026-11-01T00:00:00Z")
T = T0 + pd.Timedelta(days=10)


def frame(rows):
    """rows: (account, channel, days after T0)."""
    return pd.DataFrame([{"comment_id": f"k{i}", "author_channel_id": a, "channel_id": c, "video_id": f"v{c}",
                          "published_at": T0 + pd.Timedelta(days=d)} for i, (a, c, d) in enumerate(rows)])


def test_outcome_counts_only_commenters_who_became_shared_after_the_cutoff():
    c = frame([("a", "A", 1), ("a", "B", 2),          # shared before: not new
               ("b", "A", 1), ("b", "B", 12),         # becomes shared after the cut-off
               ("c", "A", 11), ("c", "C", 12),        # new commenter, shared after
               ("d", "B", 1), (None, "C", 12)])       # never shared; anonymous rows ignored
    y = pg.outcome(c, T, ["A", "B", "C"])
    assert y[0, 1] == y[1, 0] == 1 and y[0, 2] == 1 and y[1, 2] == 0


def test_recent_activity_decays_with_age_and_ignores_later_comments():
    c = frame([("a", "A", 10 - 14), ("b", "A", 10), ("c", "B", 9)])
    act = fl.recent_activity(c, T, ["A", "B", "C"], 14.0)
    assert act == pytest.approx([np.exp(-1), np.exp(-1 / 14), 0.0])


def test_hypotheses_follow_their_definitions():
    rng = np.random.default_rng(0)
    n = 60
    act = rng.uniform(1, 100, n)
    shared = rng.uniform(0, 50, n)
    f = pd.DataFrame({"channel_a": range(n), "channel_b": range(n), "new_shared": shared * 2,
                      "activity": act, "size_product": act, "shared": shared, "bridge": rng.uniform(size=n),
                      "bridge_k20": shared, "ppr": shared, "topic": rng.uniform(size=n),
                      "shared_x_activity": shared * np.sqrt(act), "bridge_x_activity": rng.uniform(size=n)})
    predictors, tests = pg.evaluate(f, pg.PairConfig(bootstrap=200))
    t = tests.set_index("hypothesis")
    assert t.loc["H1", "supported"]                              # growth is made from shared
    assert not t.loc["H3", "supported"] and t.loc["H3", "value"] < 0   # a random bridge does not beat counting
    p = predictors.set_index("predictor")
    assert p.loc["shared", "spearman"] == pytest.approx(1.0) and p.loc["shared", "ndcg@10"] == pytest.approx(1.0)
    assert p.loc["activity", "delta_r2_over_activity"] == 0


def test_pair_growth_run_on_synthetic_data(base):  # noqa: F811
    c = base.frames["comments"]
    late = c["published_at"].max() + pd.Timedelta(days=5)
    extra = []                                   # early commenters also comment on a channel new to them
    for i, (who, g) in enumerate(c.groupby("author_channel_id")):
        video = c.loc[~c["channel_id"].isin(set(g["channel_id"])), ["video_id", "channel_id"]].head(1)
        if len(video):
            row = c.loc[[g.index[0]]].copy()
            row["comment_id"], row["video_id"], row["channel_id"] = f"new-{i}", video.iloc[0, 0], video.iloc[0, 1]
            row["published_at"] = late
            extra.append(row)
    early = len(c)
    base.frames["comments"] = pd.concat([c, *extra], ignore_index=True)
    cfg = pg.PairConfig(quantile=0.9 * early / len(base.frames["comments"]), bootstrap=30)
    tables, meta = pg.run(base, cfg, m2v_config=TINY)
    assert meta["pairs"] == len(tables["pairs"]) > 0 and meta["new_shared_total"] > 0
    assert set(tables["predictors"]["predictor"]) == set(pg.PREDICTORS)
    assert list(tables["hypotheses"]["hypothesis"]) == ["H1", "H2", "H3", "H4", "H5"]
    assert (tables["pairs"]["channel_a"] < tables["pairs"]["channel_b"]).all()
