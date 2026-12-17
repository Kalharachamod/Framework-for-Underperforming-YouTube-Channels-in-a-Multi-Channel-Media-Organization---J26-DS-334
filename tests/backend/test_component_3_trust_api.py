"""Trust endpoint (significance, filter, bot injection, hidden links). TEST DATA: synthetic snapshot and
invented experiment tables in a temporary data folder."""

import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.api.component_3 import schemas as sc
from backend.config import Settings
from backend.main import create_app
from research.component_3.evaluation import experiment_store as store

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_component_3_api import API, SALT, A, B, C, env, get, ticking_clock  # noqa: E402
from test_evaluation import build_snapshot  # noqa: E402

FULL = {"walks_per_node": 10, "walk_length": 40, "epochs": 5}
LIGHT = {"walks_per_node": 3, "walk_length": 20, "epochs": 2}


def public(node):
    return node.removeprefix("channel:")


def significance(significant):
    return pd.DataFrame([{"channel_a": public(A), "channel_b": public(b), "shared_commenters": n, "expected_shared": e,
                          "z_score": z, "p_value": 0.01, "q_value": 0.02, "significant": public(b) in significant}
                         for b, n, e, z in ((B, 9, 2.0, 5.0), (C, 30, 40.0, None))])


def links(mrr):
    return pd.DataFrame([{"method": m, "queries": 4, "mrr": v, "auc": 0.6, "hit@1": 0.2, "precision@1": 0.2, "hit@3": 0.4,
                          "ndcg@5": 0.3, "bridge_minus_method_mrr": 0.0, "ci_low": 0.0, "ci_high": 0.0}
                         for m, v in (("audience_bridge_score", mrr), ("louvain", 0.1))])


@pytest.fixture
def sid(tmp_path, monkeypatch):
    with env(DATA_DIR=str(tmp_path), COMMENTER_HASH_SALT=SALT), ticking_clock():
        snapshot_id = build_snapshot()
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return snapshot_id


@pytest.fixture
def client(sid):
    return TestClient(create_app(Settings()))


def test_missing_experiments_are_reported_not_invented(client):
    body = get(client, f"{API}/trust")
    sc.TrustResponse.model_validate(body)
    parts = ("significance", "manipulation_filter", "bot_injection", "link_prediction")
    assert all(body[k]["status"] == "missing" for k in parts)
    assert body["significance"]["items"] == [] and body["bot_injection"]["items"] == []
    assert get(client, f"{API}/trust", 404, snapshot_id="rs-20000101T000000Z")["error"]["code"] == "not_found"
    assert get(client, f"{API}/trust", 422, snapshot_id="latest")["error"]["code"] == "invalid_parameter"


def test_significance_prefers_the_unfiltered_run_and_compares_it_with_the_filtered_one(client, sid):
    meta = {"config": {"samples": 99, "fdr": 0.05}, "pairs_tested": 2, "pairs_with_shared_commenters": 2, "significant_pairs": 1}
    effect = {"comments_before": 100, "comments_removed": 4, "commenters_before": 20, "commenters_removed": 1,
              "comments_per_rule": {"burst": 4}}
    store.save(sid, "significance", "sig-" + "1" * 12, {"pair_significance": significance({public(B)})},
               {**meta, "filtered": False, "filter": None, "created_at": "2026-01-01T00:00:00+00:00"})
    store.save(sid, "significance", "sig-" + "2" * 12, {"pair_significance": significance({public(C)})},
               {**meta, "filtered": True, "filter": effect, "created_at": "2026-01-02T00:00:00+00:00"})
    body = get(client, f"{API}/trust")
    sig = body["significance"]
    assert sig["experiment_id"] == "sig-" + "1" * 12 and sig["filtered"] is False
    assert [i["significant"] for i in sig["items"]] == [True, False] and sig["items"][0]["channel_a_name"]
    assert sig["items"][1]["z_score"] is None                                        # undefined stays empty, not 0
    assert sig["after_filter"] == {"experiment_id": "sig-" + "2" * 12, "significant_pairs": 1, "same_pairs": False}
    assert body["manipulation_filter"]["comments_removed"] == 4


def test_bot_results_are_averaged_over_the_attacked_pairs(client, sid):
    rows = [{"attack": "naive", "bots": 5, "target_source": public(s), "target_destination": public(C), "filtered": False,
             "bots_removed_share": 0.0, "method": "audience_bridge_score", "score_before": 0.0, "score_after": 0.5,
             "rank_before": 6.0, "rank_after": r, "became_top_1": r == 1, "spearman": 0.9, "kendall": 0.8}
            for s, r in ((A, 1.0), (B, 4.0))]
    store.save(sid, "bot_injection", "bots-" + "3" * 12, {"injection_results": pd.DataFrame(rows)},
               {"targets": [[public(A), public(C)], [public(B), public(C)]], "created_at": "2026-01-01T00:00:00+00:00"})
    bots = get(client, f"{API}/trust")["bot_injection"]
    assert len(bots["targets"]) == 2 and len(bots["items"]) == 1
    assert bots["items"][0]["rank_after"] == 2.5 and bots["items"][0]["best_rank"] == 1.0
    assert bots["embedding_settings"] == "unknown"                                    # nothing stored to compare with


def test_hidden_links_use_the_run_with_the_embedding_settings_of_the_score(client, sid):
    folder = store.experiment_dir(sid, "embeddings", "m2v-" + "4" * 12)
    folder.mkdir(parents=True)
    (folder / "experiment.json").write_text('{"config": {"walks_per_node": 10, "walk_length": 40, "epochs": 5}}', encoding="utf-8")
    for digit, m2v, mrr, day in (("5", FULL, 0.4, 1), ("6", LIGHT, 0.9, 2)):          # the quick run is newer
        store.save(sid, "link_prediction", "links-" + digit * 12, {"link_prediction_summary": links(mrr)},
                   {"metapath2vec": m2v, "hidden_links": 8, "tuned": {"k": 3.0}, "created_at": f"2026-01-0{day}T00:00:00+00:00"})
    r = get(client, f"{API}/trust")["link_prediction"]
    assert r["experiment_id"] == "links-" + "5" * 12 and r["embedding_settings"] == "full"
    assert r["items"][0]["method"] == "audience_bridge_score" and r["items"][0]["mrr"] == 0.4
    assert r["items"][0]["hit_at_1"] == 0.2
