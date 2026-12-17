"""Run the scoring methods on a modified copy of a snapshot's comments, in an isolated data directory.

Used by the bot-injection and link-prediction experiments. The stored snapshot is never changed. Each scenario
goes through the real pipeline (snapshot -> graph -> features -> methods); only topic similarity is reused,
because it depends on video text alone, which these experiments do not touch.

metapath2vec is retrained for every scenario. The experiments need dozens of trainings, so they use
``LIGHT_M2V`` (fewer walks and epochs) for every scenario, including the unmodified reference.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from research.component_3.evaluation import robustness as rb
from research.component_3.model import audience_bridge as ab
from research.component_3.model import baselines as bl
from research.component_3.model import metapath2vec as m2v
from research.component_3.model import ppr_diffusion as ppr
from research.component_3.model import topic_similarity as ts
from research.component_3.preprocessing import graph_features as gf
from research.component_3.preprocessing import hetero_graph as hg
from shared.utils import paths, snapshots

SCENARIO_VERSION = "1.0"   # raise when score_comments changes, so cached scenarios are not reused
LIGHT_M2V = m2v.Config(walks_per_node=3, walk_length=20, epochs=2)
PAIR = ["source_channel_id", "destination_channel_id"]
PREVIOUS = "audience_bridge_score_2_0"     # method 2.0: 1/3 diffusion, 1/3 metapath2vec, 1/3 topic
METHODS = ("audience_bridge_score", PREVIOUS, "ppr_diffusion", "ppr_unweighted", "metapath2vec_similarity",
           "topic_similarity", "louvain", "shared_commenters", "jaccard")


@dataclass
class Base:
    """Everything the scenarios of one snapshot share."""

    snapshot_id: str
    frames: dict[str, pd.DataFrame]
    topic: ts.TopicResult
    topics: pd.DataFrame | None
    video_topics: pd.DataFrame | None


def load_base(snapshot_id: str, *, encoder=None) -> Base:
    frames = rb.read_frames(snapshot_id)
    topic = ab.saved_or_new_topic_run(bl.load_input(snapshot_id), encoder=encoder)
    try:
        topics, video_topics = hg.load_topic_assignments(snapshot_id)
    except hg.GraphBuildError:      # no topic clusters: the graph has no topic nodes, as in the pipeline
        topics = video_topics = None
    return Base(snapshot_id, frames, topic, topics, video_topics)


def score_comments(base: Base, comments: pd.DataFrame, m2v_config: m2v.Config = LIGHT_M2V) -> pd.DataFrame:
    """One row per ordered channel pair: every method's raw score plus the components of the bridge score.

    ``audience_bridge_score`` is method 2.0 here, whose components include the embedding; ``score_many`` adds
    the current method from the same components (``current_score``)."""
    as_of = gf._snapshot_time(snapshots.get_research_snapshot(base.snapshot_id))
    with tempfile.TemporaryDirectory(prefix="c3scenario_") as tmp, rb.isolated_data_dir(Path(tmp)):
        sid = snapshots.create_research_snapshot(
            {**base.frames, "comments": comments}, source="evaluation_simulation", extracted_at=as_of,
            details={"simulation_of": base.snapshot_id}).snapshot_id
        graph = hg.build_graph(sid, topics=base.topics, video_topics=base.video_topics)
        fs = gf.build_features(sid, as_of=as_of, graph=graph)
        channels = sorted(graph.nodes.loc[graph.nodes["node_type"] == "channel", "node_id"])
        inp = bl.BaselineInput(sid, graph, channels, fs["channel_pair_features"], as_of)
        diffusion = ppr.run_diffusion(graph)
        plain = ppr.run_diffusion(graph, ppr.PPRConfig(comment_weighting="unweighted"))
        emb = m2v.train(graph, m2v_config)
        s = ab.score(inp, diffusion, replace(base.topic, snapshot_id=sid), ab.METHOD_2_0, emb).scores
        louvain = bl.run_louvain(inp, bl.LouvainConfig()).relationships
    out = s[PAIR + ["audience_bridge_score", "normalized_diffusion", "normalized_embedding_similarity",
                    "normalized_topic_similarity", "topic_coverage_confidence", "shared_commenters"]].copy()
    out["ppr_diffusion"] = s["raw_diffusion_score"]
    out["metapath2vec_similarity"] = s["raw_embedding_similarity"]
    out["topic_similarity"] = s["raw_topic_similarity"]
    out = out.merge(plain.results[PAIR + ["diffusion_score"]].rename(columns={"diffusion_score": "ppr_unweighted"}),
                    how="left", on=PAIR)
    out = out.merge(louvain[PAIR + ["community_relationship"]].rename(columns={"community_relationship": "louvain"}),
                    how="left", on=PAIR)
    pf = fs["channel_pair_features"]
    jac = {}
    for a, b, v in zip(pf["channel_a"], pf["channel_b"], pf["jaccard_similarity"]):
        jac[(a, b)] = jac[(b, a)] = float(v)
    out["jaccard"] = [jac.get(k, 0.0) for k in zip(out["source_channel_id"], out["destination_channel_id"])]
    numeric = [c for c in out.columns if c not in PAIR]
    out[numeric] = out[numeric].astype("Float64").astype(float)
    return out.sort_values(PAIR).reset_index(drop=True)


def current_score(table: pd.DataFrame, config: ab.BridgeConfig = ab.BridgeConfig()) -> pd.DataFrame:
    """The stored components combined with the current bridge score; method 2.0 is kept as ``PREVIOUS``."""
    if config.uses_embeddings:
        raise ValueError("current_score combines diffusion and topic only")
    n = table["shared_commenters"]
    base = config.w_diffusion * table["normalized_diffusion"] + config.w_topic * table["normalized_topic_similarity"]
    score = base * n / (n + config.confidence_k) * table["topic_coverage_confidence"]
    return table.rename(columns={"audience_bridge_score": PREVIOUS}).assign(audience_bridge_score=score)


# --- parallel execution --------------------------------------------------------------------------

_BASE: Base | None = None


def _start_worker(snapshot_id: str) -> None:
    global _BASE
    _BASE = load_base(snapshot_id)


def _score_in_worker(args: tuple[pd.DataFrame, m2v.Config]) -> pd.DataFrame:
    return score_comments(_BASE, *args)


def _key(base: Base, comments: pd.DataFrame, config: m2v.Config) -> str:
    """Identity of one scenario: its comments, the snapshot, the topic run and every setting that matters."""
    digest = hashlib.sha256(pd.util.hash_pandas_object(comments, index=False).to_numpy().tobytes())
    clusters = None if base.video_topics is None else \
        int(pd.util.hash_pandas_object(base.video_topics, index=False).sum())
    digest.update(json.dumps([SCENARIO_VERSION, base.snapshot_id, base.topic.experiment_id, clusters, config.to_dict(),
                              ppr.PPRConfig().to_dict(), ab.METHOD_2_0.method_version], sort_keys=True).encode())
    return digest.hexdigest()[:24]


def score_many(base: Base, variants: list[pd.DataFrame], *, m2v_config: m2v.Config = LIGHT_M2V, jobs: int = 1,
               progress=None) -> list[pd.DataFrame]:
    """``score_comments`` for every variant, in order. Identical variants are scored once; ``jobs`` > 1 uses
    that many processes (results do not depend on it).

    Every finished scenario is stored in data/cache/component_3_scenarios/, so an interrupted run continues
    where it stopped when the same command is started again. The folder can be deleted at any time."""
    cache = paths.get_data_paths().root / "cache" / "component_3_scenarios"
    keys = [_key(base, v, m2v_config) for v in variants]
    unique = dict(zip(keys, variants))
    done = {k: pd.read_parquet(cache / f"{k}.parquet") for k in unique if (cache / f"{k}.parquet").is_file()}

    def finish(key: str, table: pd.DataFrame) -> None:
        cache.mkdir(parents=True, exist_ok=True)
        staging = cache / f".{key}.{os.getpid()}.staging"
        table.to_parquet(staging, index=False)
        os.replace(staging, cache / f"{key}.parquet")
        done[key] = pd.read_parquet(cache / f"{key}.parquet")   # same types as a resumed run
        if progress:
            progress(len(done), len(unique))

    if progress and done:
        progress(len(done), len(unique))
    todo = [k for k in unique if k not in done]
    if jobs <= 1:
        for k in todo:
            finish(k, score_comments(base, unique[k], m2v_config))
    elif todo:
        from concurrent.futures import ProcessPoolExecutor, as_completed

        with ProcessPoolExecutor(jobs, initializer=_start_worker, initargs=(base.snapshot_id,)) as pool:
            futures = {pool.submit(_score_in_worker, (unique[k], m2v_config)): k for k in todo}
            for f in as_completed(futures):
                finish(futures[f], f.result())
    return [current_score(done[k]) for k in keys]
