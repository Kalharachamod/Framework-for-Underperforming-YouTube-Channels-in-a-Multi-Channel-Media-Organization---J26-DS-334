"""Tests for the bot-injection and link-prediction experiments and the unweighted PPR baseline.
TEST DATA: the synthetic snapshot of test_evaluation.py and invented comments; never real data."""

import numpy as np
import pandas as pd
import pytest

from research.component_3.evaluation import bot_injection as bi
from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import link_prediction as lp
from research.component_3.evaluation import robustness as rb
from research.component_3.evaluation import scenario as sc
from research.component_3.model import audience_bridge as ab
from research.component_3.model import baselines as bl
from research.component_3.model import metapath2vec as m2v
from research.component_3.model import ppr_diffusion as ppr
from shared.utils import snapshots as s
from tests.component_3.test_evaluation import CH, FakeEncoder, sid, ticking  # noqa: F401  (fixtures)

TINY = m2v.Config(dimensions=8, walks_per_node=2, walk_length=8, window=2, negative=2, epochs=1)
INJECT = bi.InjectionConfig(bot_counts=(4,), bot_shares=(), targets=1, min_commenters=1, single_account_comments=12)


@pytest.fixture
def base(sid):  # noqa: F811
    return sc.load_base(sid, encoder=FakeEncoder())


# --- unweighted PPR ---------------------------------------------------------------------------

def test_unweighted_ppr_ignores_comment_counts_and_keeps_old_ids(sid):  # noqa: F811
    assert "comment_weighting" not in ppr.PPRConfig().to_dict()
    graph = bl.load_input(sid).graph
    heavy = type(graph)(graph.snapshot_id, graph.nodes, graph.edges.copy())
    first = heavy.edges.index[heavy.edges["relation"] == "comments"][0]
    heavy.edges.loc[first, "weight"] = 50
    plain = ppr.PPRConfig(comment_weighting="unweighted")
    score = lambda g, c: ppr.run_diffusion(g, c).results["diffusion_score"].to_numpy()  # noqa: E731
    assert np.allclose(score(graph, plain), score(heavy, plain))
    assert not np.allclose(score(graph, ppr.PPRConfig()), score(heavy, ppr.PPRConfig()))
    with pytest.raises(ppr.DiffusionError):
        ppr.run_diffusion(graph, ppr.PPRConfig(comment_weighting="x"))


# --- scenarios ----------------------------------------------------------------------------------

def test_scenario_on_unchanged_comments_equals_the_pipeline(base):
    inp = bl.load_input(base.snapshot_id)
    expected = ab.run(base.snapshot_id, ab.METHOD_2_0, inp=inp, topic=base.topic, m2v_config=TINY).scores
    got = sc.score_comments(base, base.frames["comments"], TINY)
    m = got.merge(expected, on=sc.PAIR, suffixes=("", "_full"))
    assert len(m) == len(expected) == 42
    assert np.allclose(m["audience_bridge_score"], m["audience_bridge_score_full"].astype(float), equal_nan=True)
    rebuilt = lp.bridge_matrix(got, (1 / 3, 1 / 3, 1 / 3), 3.0)
    assert np.allclose(rebuilt, got["audience_bridge_score"], equal_nan=True)
    now = sc.current_score(got).merge(ab.run(base.snapshot_id, inp=inp, topic=base.topic).scores, on=sc.PAIR,
                                      suffixes=("", "_full"))
    assert np.allclose(now["audience_bridge_score"], now["audience_bridge_score_full"].astype(float), equal_nan=True)
    assert np.allclose(now[sc.PREVIOUS], got["audience_bridge_score"], equal_nan=True)
    assert [x.snapshot_id for x in s.list_research_snapshots()] == [base.snapshot_id]   # nothing was left behind


# --- bot injection --------------------------------------------------------------------------------

def test_injected_accounts_link_the_target_and_leave_real_comments_alone(base):
    comments, as_of = base.frames["comments"], pd.Timestamp("2026-10-01T00:00:00Z")
    target = bi.choose_targets(comments, INJECT)[0]
    people = {c: set(a) for c, a in comments.groupby("channel_id")["author_channel_id"]}
    assert not people[target[0]] & people[target[1]]
    for attack, n in (("single_account", 1), ("naive", 4), ("stealthy", 4)):
        out, ids = bi.inject(comments, target, attack, n, as_of, INJECT)
        pd.testing.assert_frame_equal(out.iloc[:len(comments)], comments)
        fake = out.iloc[len(comments):]
        assert set(fake["author_channel_id"]) == ids and len(ids) == n
        assert (fake.groupby("author_channel_id")["channel_id"].nunique() == 2).all()
        assert (fake["published_at"] <= as_of).all()
        pd.testing.assert_frame_equal(out, bi.inject(comments, target, attack, n, as_of, INJECT)[0])
    with pytest.raises(ValueError):
        bi.inject(comments, target, "single_account", 2, as_of, INJECT)


def test_attack_creates_a_bridge_and_the_filter_removes_the_naive_one(base):
    # the shared fixture repeats one comment text; give real comments distinct texts so only bots look coordinated
    c = base.frames["comments"]
    base.frames["comments"] = c.assign(comment_text=pd.Series([f"w{i}" for i in range(len(c))], dtype="string"))
    results, meta = bi.run(base, INJECT, m2v_config=TINY)
    r = results[results["method"] == "audience_bridge_score"].set_index(["attack", "filtered"])
    assert (r["score_before"] == 0).all()
    assert r.loc[("naive", False), "score_after"] > 0
    assert r.loc[("naive", True), "score_after"] == 0 and r.loc[("naive", True), "bots_removed_share"] == 1
    assert r.loc[("naive", True), "spearman"] == pytest.approx(1)
    assert r.loc[("stealthy", False), "bots_removed_share"] == 0
    topic = results[results["method"] == "topic_similarity"]
    assert (topic["score_before"] == topic["score_after"]).all()      # video text is not attacked
    assert list(results.columns) == bi.COLUMNS and len(meta["targets"]) == 1


# --- link prediction --------------------------------------------------------------------------------

def test_folds_hide_one_link_per_commenter_without_leaking(base):
    comments, cfg = base.frames["comments"], lp.LinkConfig(folds=3, tuning_folds=1)
    hidden = lp.make_folds(comments, cfg)
    multi = comments.groupby("author_channel_id")["channel_id"].nunique()
    assert set(hidden["author_channel_id"]) == set(multi[multi > 1].index) and hidden["author_channel_id"].is_unique
    part = hidden[hidden["fold"] == 0]
    train = lp.hide(comments, part)
    left = set(zip(train["author_channel_id"], train["channel_id"]))
    assert not left & set(zip(part["author_channel_id"], part["channel_id"]))
    assert set(part["author_channel_id"]) <= set(train["author_channel_id"])


def test_query_metrics_known_values_and_ties():
    x = np.array([0.9, 0.5, 0.1, 0.0])
    top = lp.query_metrics(x, 0, (1, 3))
    assert top == {"mrr": 1, "auc": 1, "hit@1": 1, "precision@1": 1, "ndcg@1": 1, "hit@3": 1,
                   "precision@3": pytest.approx(1 / 3), "ndcg@3": 1}
    second = lp.query_metrics(x, 1, (1, 3))
    assert second["mrr"] == 0.5 and second["auc"] == pytest.approx(2 / 3) and second["hit@1"] == 0
    tied = lp.query_metrics(np.zeros(4), 2, (1,))         # no information = chance level
    assert tied["auc"] == 0.5 and tied["hit@1"] == 0.25 and tied["mrr"] == pytest.approx((1 + 1/2 + 1/3 + 1/4) / 4)
    assert lp.query_metrics(np.array([0.1, np.nan]), 1, (1,))["auc"] == 0


def test_link_prediction_end_to_end_and_write_once(base):
    cfg = lp.LinkConfig(folds=3, tuning_folds=1, grid_k=(1.0, 3.0), grid_step=0.5, bootstrap=50)
    tables, meta = lp.run(base, cfg, m2v_config=TINY)
    summary = tables["link_prediction_summary"].set_index("method")
    assert {*sc.METHODS, lp.TUNED, "popularity"} == set(summary.index)
    assert summary["auc"].between(0, 1).all() and summary.loc[lp.DEFAULT, "bridge_minus_method_mrr"] == 0
    assert (summary["queries"] == sum(meta["queries_per_fold"][1:])).all()
    assert len(tables["tuning_grid"]) == 6 * 2
    path = store.save(base.snapshot_id, lp.KIND, "links-test", tables, meta)
    assert store.save(base.snapshot_id, lp.KIND, "links-test", tables, meta) == path
    loaded, m = store.load(path)
    assert len(loaded["tuning_grid"]) == 12 and m["experiment_id"] == "links-test"
    assert m["provenance"]["python"] and "pandas" in m["provenance"]["packages"]
    with pytest.raises(FileExistsError):
        store.save(base.snapshot_id, lp.KIND, "links-test", {**tables, "tuning_grid": tables["tuning_grid"].head(1)}, meta)


def test_scenarios_are_scored_once_and_resumed_from_the_cache(base, monkeypatch):
    calls = []
    real = sc.score_comments
    monkeypatch.setattr(sc, "score_comments", lambda *a, **k: calls.append(1) or real(*a, **k))
    c = base.frames["comments"]
    less = rb.subsample(c, 0.5, 0)
    a, b, again = sc.score_many(base, [c, less, c.copy()], m2v_config=TINY)
    assert len(calls) == 2
    pd.testing.assert_frame_equal(a, again)
    assert not a["shared_commenters"].equals(b["shared_commenters"])
    resumed = sc.score_many(base, [c, less], m2v_config=TINY)               # a restarted run
    assert len(calls) == 2
    pd.testing.assert_frame_equal(resumed[0], a)
    sc.score_many(base, [c], m2v_config=m2v.Config(**{**TINY.__dict__, "epochs": 2}))   # other settings: recomputed
    assert len(calls) == 3


def test_provenance_records_code_and_environment(monkeypatch):
    p = store.provenance()
    assert set(p) == {"git_commit", "git_branch", "uncommitted_changes", "python", "platform", "packages"}
    assert p["packages"]["numpy"] and p["python"].count(".") == 2
    monkeypatch.setattr(store, "_git", lambda *a: None)              # no git on the machine: recorded as unknown
    q = store.provenance()
    assert q["git_commit"] is None and q["uncommitted_changes"] is None
