"""Peer comparison: which publishing practices go with better results on Derana and on similar peers.

Every rule is fixed in docs/component_1_peer_plan.md, written before any result. In short:

- Data: the peer snapshot (results/peer_snapshot/, used only after its file hash, schema, content
  hash and channel list match its manifest and the peer config), the verified training freeze,
  and the run 5 similarity_weighted models and inputs (used only after the saved models
  reproduce every saved run 5 test score). No holdout file is read. No database, .env or API.
- Targets: the 10 Derana channels with a run 5 similarity_weighted model.
- Matching: profile v2 on both sides with identical definitions (log subscribers, short share,
  median log duration, log uploads per week over the common window 1 Oct 2026 to the freeze
  cutoff, top category shares); log videos and log views per video are dropped for both. The
  25 profiles are z-scored together (strategies.similarity_matrix), cosine, negatives clipped.
  Each target keeps its top 3 peers with similarity at least 0.5.
- Peer label: within each peer channel and 7-day age bin (7-13, 14-20, ... days at fetch time),
  above_peer_baseline = views above the median; bins with fewer than 5 videos are dropped.
- Peer model per target: XGBoost, run 5's similarity_weighted settings (max_depth 4,
  min_child_weight 5, 200 trees, learning rate 0.1, seed 42), weights 0.25 + 0.75 * s, on
  the matched peers' labelled videos; inputs: duration, hour, weekday, gap, category and the
  20 text features. Sanity check: trained on videos aged 21 days or more, scored on the newest
  two weeks; ROC-AUC below 0.55 (or fewer than 20 newest videos, or one class) is weak.
- Effects: mean change in predicted chance when a practice value is set, against the videos'
  own values (Derana model on the target's freeze videos, peer model on the matched peers'
  labelled videos). Classes and suggestions as in the plan.

Writes research/component_1/results/peer_comparison/ (git-ignored) once, through a temporary
folder renamed at the end; refuses if it exists. Peer
channels are "Peer channel A", "B", ... (config order) in every file except peer_key.csv.
Never prints or writes a video id, title, description or tag.

Usage (packages: research/component_1/requirements-modeling.txt):
    .venv/Scripts/python.exe -I -B research/component_1/modeling/peer_comparison.py --dry-run
    .venv/Scripts/python.exe -I -B research/component_1/modeling/peer_comparison.py
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import shutil
import string
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping, NamedTuple, Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
PRE = HERE.parent / "preprocessing"
snapshot = _load("c1_peer_snapshot_for_comparison", PRE / "peer_snapshot.py")
freeze = snapshot.freeze
features = _load("c1_features_for_peer_comparison", PRE / "features.py")
text_features = _load("c1_text_features_for_peer_comparison", PRE / "text_features.py")
strategies = _load("c1_strategies_for_peer_comparison", HERE / "strategies.py")
algorithms = _load("c1_algorithms_for_peer_comparison", HERE / "algorithms.py")
counterfactuals = _load("c1_counterfactuals_for_peer_comparison", HERE / "counterfactuals.py")

ROOT = freeze.ROOT
PLAN = ROOT / "docs/component_1_peer_plan.md"
PLAN_MARKERS = ("# Component 1 peer comparison plan (pre-registered)", "## Peer model", "## Classes")
OUT_DIR = freeze.RESULTS / "peer_comparison"
RUN5_NAME = "run5_text"
STRATEGY = "similarity_weighted"
RUN5_SETTINGS = "max_depth=4, min_child_weight=5, alpha=0.25, k=all"  # the plan's settings; checked against run 5
MAX_DEPTH, MIN_CHILD_WEIGHT, ALPHA = 4, 5, 0.25
TOLERANCE = 1e-6

START = snapshot.START  # 1 Oct 2026, Asia/Colombo
COLOMBO = features.COLOMBO
TOP_PEERS, MIN_SIMILARITY = 3, 0.5
MIN_CATEGORY_SHARE = strategies.MIN_CATEGORY_SHARE
SHORT_MAX_SECONDS = strategies.SHORT_MAX_SECONDS
BIN_DAYS, FIRST_AGE, MIN_BIN_VIDEOS = 7, 7, 5
SANITY_MIN_AGE, NEWEST = 21, (7, 14)  # train on 21 days or more; score the bins 7-13 and 14-20
MIN_NEWEST, WEAK_BELOW = 20, 0.55
MARGIN = 0.02
MAX_SUGGESTIONS = 3

TEXT = tuple(text_features.FEATURE_COLUMNS)
PEER_COLUMNS = ("duration_seconds", "publish_hour", "publish_weekday", "days_since_previous_upload", "category_id", *TEXT)
WORKS, AVOID, PEER_ONLY, UNCLEAR = "Works for both", "Avoid", "Peer only", "Unclear"
NOTES = {
    "causal": "Correlational, not causal: the effects describe the models, not proof that a practice causes better results.",
    "label": "The peer label (views at the fetch date, above the median of the channel and 7-day age bin) is not the "
             "Derana label (7-day views above the channel's own prior baseline); effects are compared by direction only.",
    "text": "Only the form of the text is used (run 5 text-style features); no topics or words, so no overlap with "
            "Component 2.",
    "peers": "Peer channels are named Peer channel A, B, ... (config order); only peer_key.csv holds their ids.",
}


class PeerError(Exception):
    """The comparison was refused before anything was written. The message holds no video text."""


class Practice(NamedTuple):
    name: str
    column: str
    values: np.ndarray            # the value set for each bin
    typical: float | None         # the target's median (most common for hour and weekday)
    typical_bin: int | None
    edges: np.ndarray | None      # quintile edges, for the quintile practices only

    def bin_of(self, value: float) -> int:
        if self.edges is not None:
            return int(np.digitize(value, self.edges))
        return int(np.argmin(np.abs(self.values - np.clip(value, self.values.min(), self.values.max()))))


def peer_name(index: int) -> str:
    letters = string.ascii_uppercase
    return f"Peer channel {letters[index] if index < 26 else letters[index // 26 - 1] + letters[index % 26]}"


# Checks ---------------------------------------------------------------------------------------

def check_plan(path: Path = PLAN) -> None:
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if not all(marker in text for marker in PLAN_MARKERS):
        raise PeerError("docs/component_1_peer_plan.md is not in place")


def check_out_dir(out_dir: Path) -> None:
    if Path(out_dir).exists():
        raise PeerError(f"{Path(out_dir).name}/ exists: the comparison runs once")


def load_snapshot(folder: Path, peers: Sequence[str]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """The snapshot after its file hash, schema, content hash, row count and channel list match its manifest."""
    parquet, manifest_path = Path(folder) / snapshot.OUT_NAME, Path(folder) / snapshot.MANIFEST_NAME
    if not parquet.is_file() or not manifest_path.is_file():
        raise PeerError(f"{snapshot.OUT_NAME} or {snapshot.MANIFEST_NAME} is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("files", {}).get("parquet") != parquet.name or \
            freeze.file_sha256(parquet) != manifest["files"].get("parquet_sha256"):
        raise PeerError("the peer snapshot file does not match its manifest")
    table = pq.read_table(parquet)
    if table.schema != snapshot.OUT_SCHEMA:
        raise PeerError("the peer snapshot schema is not peer_snapshot.OUT_SCHEMA")
    if freeze.content_sha256(table) != manifest.get("content_sha256") or table.num_rows != manifest.get("videos"):
        raise PeerError("the peer snapshot content does not match its manifest")
    if [c.get("channel_id") for c in manifest.get("channels", [])] != list(peers):
        raise PeerError("the peer snapshot was not taken for the channels of the peer config, in its order")
    frame = table.to_pandas()
    if not set(frame["channel_id"]) <= set(peers) or frame["video_id"].duplicated().any():
        raise PeerError("the peer snapshot holds another channel or a video twice")
    return frame, manifest


def load_run5(run5_dir: Path, freeze_manifest: Mapping[str, Any]) -> dict[str, Any]:
    """The run 5 similarity_weighted models and inputs, after the models reproduce every saved test score."""
    run5_dir = Path(run5_dir)
    info = json.loads((run5_dir / "run.json").read_text(encoding="utf-8"))
    if info.get("content_sha256") != freeze_manifest["content_sha256"]:
        raise PeerError("run 5 was made on another freeze")
    index = pd.read_csv(run5_dir / "models/index.csv", dtype={"channel_id": str}).query("strategy == @STRATEGY")
    if index.empty or set(index["settings"]) != {RUN5_SETTINGS}:
        raise PeerError("the run 5 similarity_weighted settings are not those of the plan")
    train = pd.read_parquet(run5_dir / "models/inputs_base_train.parquet")
    test = pd.read_parquet(run5_dir / "models/inputs_base_test.parquet")
    columns = list(train.columns)
    if list(test.columns) != columns or not set(TEXT) <= set(columns):
        raise PeerError("the run 5 inputs do not have the run 5 columns")
    saved = pd.read_csv(run5_dir / "test_predictions.csv", dtype={"video_id": str, "channel_id": str})
    saved = saved[(saved["algorithm"] == "xgboost") & (saved["strategy"] == STRATEGY)]
    models = {c: load_booster(run5_dir / "models" / f) for c, f in zip(index["channel_id"], index["file"])}
    checked = 0
    for channel, model in models.items():
        own = saved[saved["channel_id"] == channel]
        if len(own) and not np.allclose(predict(model, columns, test.loc[own["video_id"]]), own["score"], rtol=0, atol=TOLERANCE):
            raise PeerError("the saved run 5 models do not reproduce the saved run 5 test scores")
        checked += len(own)
    if checked != len(saved):
        raise PeerError("a saved run 5 test score has no saved run 5 model")
    return {"targets": sorted(models), "models": models, "columns": columns, "train": train, "test": test,
            "reproduced": checked, "run_json": info}


def load_booster(path: Path):
    import xgboost
    model = xgboost.Booster()
    model.load_model(path)
    return model


def predict(model, columns: Sequence[str], rows: pd.DataFrame) -> np.ndarray:
    import xgboost
    data = xgboost.DMatrix(rows[list(columns)].to_numpy(dtype="float64"), feature_names=list(columns), nthread=1)
    return np.asarray(model.predict(data), dtype="float64")


# Peer videos and labels -----------------------------------------------------------------------

def peer_videos(frame: pd.DataFrame, with_text: bool = True) -> pd.DataFrame:
    """One row per snapshot video with the peer model inputs; the title, description and tags are dropped here."""
    out = frame[["video_id", "channel_id", "published_at", "fetched_at", "view_count", "duration_seconds",
                 "category_id"]].copy()
    out["published_at"] = pd.to_datetime(out["published_at"], utc=True)
    out["fetched_at"] = pd.to_datetime(out["fetched_at"], utc=True)
    out["duration_seconds"] = out["duration_seconds"].astype("float64").where(out["duration_seconds"] != 0)
    out["category_id"] = out["category_id"].map(lambda v: None if pd.isna(v) else str(v))
    local = out["published_at"].dt.tz_convert(COLOMBO)
    out["publish_hour"], out["publish_weekday"] = local.dt.hour.astype("float64"), local.dt.weekday.astype("float64")
    order = out.sort_values(["channel_id", "published_at", "video_id"])
    out["days_since_previous_upload"] = (order.groupby("channel_id")["published_at"].diff() / pd.Timedelta(days=1)).reindex(out.index)
    if with_text:
        text = text_features.text_features(frame[["video_id", "title", "description", "tags"]])
        out = out.join(text.drop(columns="video_id").set_axis(out.index))
    return out.reset_index(drop=True)


def peer_labels(videos: pd.DataFrame, names: Mapping[str, str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The labelled peer videos (age bins of 7 days from 7, at least 5 videos per channel and bin) and the bin counts."""
    v = videos[videos["view_count"].notna()].copy()
    age = np.floor((v["fetched_at"] - v["published_at"]) / pd.Timedelta(days=1))
    v = v[age >= FIRST_AGE].copy()
    v["bin_start"] = (FIRST_AGE + BIN_DAYS * ((age[age >= FIRST_AGE] - FIRST_AGE) // BIN_DAYS)).astype(int)
    groups = v.groupby(["channel_id", "bin_start"])["view_count"]
    v["videos_in_bin"], v["median_views"] = groups.transform("size"), groups.transform("median")
    summary = (v.groupby(["channel_id", "bin_start"]).agg(videos=("view_count", "size"), median_views=("view_count", "median"))
               .reset_index())
    summary["kept"] = summary["videos"] >= MIN_BIN_VIDEOS
    summary.insert(0, "peer", summary.pop("channel_id").map(names))
    kept = v[v["videos_in_bin"] >= MIN_BIN_VIDEOS].copy()
    kept["above_peer_baseline"] = (kept["view_count"] > kept["median_views"]).astype(int)
    return kept.drop(columns=["videos_in_bin", "median_views"]).reset_index(drop=True), summary


# Profiles and matching ------------------------------------------------------------------------

def profiles(derana_videos: pd.DataFrame, derana_subscribers: pd.Series, peer_rows: pd.DataFrame,
             peer_subscribers: pd.Series, channels: Sequence[str], end: pd.Timestamp) -> pd.DataFrame:
    """Profile v2 with the plan's identical definitions for both sides, one row per channel (targets, then peers)."""
    start, end = pd.Timestamp(START), pd.Timestamp(end)
    rows = pd.concat([derana_videos, peer_rows])[["channel_id", "published_at", "duration_seconds", "category_id"]]
    rows = rows[(rows["published_at"] >= start) & (rows["published_at"] < end) & rows["channel_id"].isin(channels)].copy()
    rows["duration_seconds"] = rows["duration_seconds"].astype("float64")
    weeks = (end - start) / pd.Timedelta(days=7)
    by = rows.groupby("channel_id")
    out = pd.DataFrame(index=pd.Index(list(channels), name="channel_id"))
    out["log_subscribers"] = np.log10(1 + pd.concat([derana_subscribers, peer_subscribers]).astype("float64")).reindex(out.index)
    out["short_share"] = by["duration_seconds"].agg(lambda s: float((s <= SHORT_MAX_SECONDS).mean()))
    out["median_log_duration"] = by["duration_seconds"].agg(lambda s: float(np.log10(1 + s).median()))
    out["log_uploads_per_week"] = np.log10(1 + by.size() / weeks)
    shares = pd.crosstab(rows["channel_id"], rows["category_id"], normalize="index").reindex(out.index)
    for category in shares.columns[shares.mean() >= MIN_CATEGORY_SHARE]:
        out[f"category_{category}_share"] = shares[category]
    return out


def zscored(profile: pd.DataFrame) -> pd.DataFrame:
    spread = profile.std(ddof=0)
    return ((profile - profile.mean()) / spread.where(spread > 0, 1)).fillna(0)


def matches(similarity: pd.DataFrame, targets: Sequence[str], peers: Sequence[str]) -> dict[str, list[tuple[str, float]]]:
    """Each target's top 3 peers with similarity (clipped to [0, 1]) at least 0.5; a tie keeps the config order."""
    out = {}
    for target in targets:
        ranked = similarity.loc[target, list(peers)].clip(0, 1).sort_values(ascending=False, kind="stable")
        out[target] = [(p, float(s)) for p, s in ranked.head(TOP_PEERS).items() if s >= MIN_SIMILARITY]
    return out


# Peer model -----------------------------------------------------------------------------------

def peer_design(rows: pd.DataFrame, categories: Sequence[str]) -> pd.DataFrame:
    return strategies.design_matrix(rows, PEER_COLUMNS, {"category_id": list(categories)})


def fit_peer(rows: pd.DataFrame, similarity: Mapping[str, float]):
    """The peer model on rows (labelled videos of the matched peers), weights 0.25 + 0.75 * s; score(rows)."""
    categories = sorted(rows["category_id"].dropna().unique())
    weight = ALPHA + (1 - ALPHA) * rows["channel_id"].map(dict(similarity)).to_numpy(dtype="float64")
    score = algorithms.xgboost_fit(max_depth=MAX_DEPTH, min_child_weight=MIN_CHILD_WEIGHT)(
        peer_design(rows, categories), rows["above_peer_baseline"].to_numpy(), weight)
    return lambda frame: score(frame), categories


def sanity(rows: pd.DataFrame, similarity: Mapping[str, float]) -> dict[str, Any]:
    from sklearn.metrics import roc_auc_score
    train, new = rows[rows["bin_start"] >= SANITY_MIN_AGE], rows[rows["bin_start"].isin(NEWEST)]
    out = {"train_videos": len(train), "newest_videos": len(new), "newest_above": int(new["above_peer_baseline"].sum()),
           "roc_auc": None}
    if train["above_peer_baseline"].nunique() < 2 or len(new) < MIN_NEWEST or new["above_peer_baseline"].nunique() < 2:
        return {**out, "weak": True, "reason": "too few videos or one class"}
    score, categories = fit_peer(train, similarity)
    auc = float(roc_auc_score(new["above_peer_baseline"], score(peer_design(new, categories))))
    weak = auc < WEAK_BELOW
    return {**out, "roc_auc": round(auc, 6), "weak": weak, "reason": f"ROC-AUC below {WEAK_BELOW}" if weak else ""}


# Practices, effects, classes, suggestions -----------------------------------------------------

def practices(own: pd.DataFrame) -> list[Practice]:
    """The practices of one target from its training rows: the Refinement 1 grid and the text bins of the plan."""
    with_text = own[own["text_missing"] == 0] if "text_missing" in own else own
    out = []

    def add(name, column, values, typical, edges=None):
        values = np.asarray(values, dtype="float64")
        if len(values) == 0:
            return
        p = Practice(name, column, values, None if typical is None or pd.isna(typical) else float(typical), None, edges)
        out.append(p._replace(typical_bin=None if p.typical is None else p.bin_of(p.typical)))

    q = counterfactuals._quantiles
    add("length", "duration_seconds", q(own["duration_seconds"], counterfactuals.LENGTH_QUANTILES),
        own["duration_seconds"].median())
    for name, column, n in (("hour", "publish_hour", 24), ("weekday", "publish_weekday", 7)):
        known = own[column].dropna()
        add(name, column, np.arange(n), known.mode().min() if len(known) else None)
    add("gap", "days_since_previous_upload",
        q(own["days_since_previous_upload"], counterfactuals.GAP_QUANTILES, counterfactuals.GAP_DECIMALS),
        own["days_since_previous_upload"].median())
    for column in ("title_chars", "description_chars", "description_lines", "tag_count"):
        known = with_text[column].dropna().astype("float64")
        if known.empty:
            continue
        edges = np.unique(known.quantile([0.2, 0.4, 0.6, 0.8]).to_numpy())
        bins = np.digitize(known, edges)
        values = np.array([known[bins == b].median() if (bins == b).any() else np.nan for b in range(len(edges) + 1)])
        add(column, column, values, known.median(), edges)
    for column in ("title_sinhala_share", "title_latin_share", "title_upper_share_latin"):
        add(column, column, [0, 0.25, 0.5, 0.75, 1], with_text[column].median())
    for column in ("title_question_count", "title_exclamation_count", "title_emoji_count", "title_separator_count",
                   "title_hashtag_count", "description_url_count", "description_hashtag_count"):
        add(column, column, [0, 1, 2, 3], with_text[column].median())
    for column in ("title_has_digit", "description_has_timestamps"):
        add(column, column, [0, 1], with_text[column].median())
    return out


def with_value(frame: pd.DataFrame, practice: Practice, value: float) -> pd.DataFrame:
    """frame with the practice set to value; on the Derana inputs duration_bucket follows the length."""
    out = frame.copy()
    out[practice.column] = value
    if practice.name == "length":
        for bucket, on in (("unknown", False), ("short", value <= SHORT_MAX_SECONDS), ("long", value > SHORT_MAX_SECONDS)):
            if f"duration_bucket_{bucket}" in out:
                out[f"duration_bucket_{bucket}"] = float(on)
    return out


def classify(derana: float, peer: float) -> str:
    if derana > MARGIN and peer > MARGIN:
        return WORKS
    if derana < -MARGIN and peer < -MARGIN:
        return AVOID
    if peer > MARGIN and derana <= 0:
        return PEER_ONLY
    return UNCLEAR


def effects(target_practices: Sequence[Practice], derana_score: Callable[[pd.DataFrame], np.ndarray],
            derana_rows: pd.DataFrame, peer_score: Callable[[pd.DataFrame], np.ndarray], peer_rows: pd.DataFrame
            ) -> pd.DataFrame:
    base_d, base_p = derana_score(derana_rows), peer_score(peer_rows)
    rows = []
    for p in target_practices:
        for b, value in enumerate(p.values):
            if np.isnan(value):
                continue
            d = float(np.mean(derana_score(with_value(derana_rows, p, value)) - base_d))
            e = float(np.mean(peer_score(with_value(peer_rows, p, value)) - base_p))
            rows.append({"practice": p.name, "bin": b, "value": float(value), "typical_bin": p.typical_bin == b,
                         "derana_effect": round(d, 6), "peer_effect": round(e, 6), "class": classify(d, e)})
    return pd.DataFrame(rows)


def suggestions(table: pd.DataFrame, target_practices: Sequence[Practice]) -> pd.DataFrame:
    """"Works for both" values outside the target's typical bin; at most one per practice and three in all."""
    typical = {p.name: p.typical for p in target_practices}
    works = table[(table["class"] == WORKS) & ~table["typical_bin"].astype(bool)].copy() if len(table) else table
    if works.empty:
        return pd.DataFrame(columns=["rank", "practice", "value", "typical_value", "derana_effect", "peer_effect", "smaller_effect"])
    works["smaller_effect"] = works[["derana_effect", "peer_effect"]].min(axis=1)
    best = works.sort_values(["smaller_effect", "bin"], ascending=[False, True], kind="stable").drop_duplicates("practice")
    best = best.head(MAX_SUGGESTIONS).reset_index(drop=True)
    best.insert(0, "rank", best.index + 1)
    best["typical_value"] = best["practice"].map(typical)
    return best[["rank", "practice", "value", "typical_value", "derana_effect", "peer_effect", "smaller_effect"]]


# Run ------------------------------------------------------------------------------------------

def prepare(load_freeze: Callable, run5_dir: Path | None, snapshot_dir: Path, config_path: Path,
            log: Callable[[str], None]) -> dict[str, Any]:
    """Every check, the profiles and the matching (also for --dry-run)."""
    peers = snapshot.load_peers(config_path)
    names = {c: peer_name(i) for i, c in enumerate(peers)}
    log("checking the peer snapshot against its manifest")
    frame, snap_manifest = load_snapshot(snapshot_dir, peers)
    log(f"peer snapshot: {len(peers)} channels, {len(frame)} videos")
    log("loading the verified training freeze")
    obs, freeze_manifest = load_freeze()
    cutoff = pd.Timestamp(freeze.manifest_cutoff(freeze_manifest))
    run5_dir = Path(run5_dir) if run5_dir is not None else freeze.RESULTS / "modeling" / freeze_manifest["freeze_id"] / RUN5_NAME
    log("checking that the saved run 5 models reproduce the run 5 test scores")
    run5 = load_run5(run5_dir, freeze_manifest)
    log(f"run 5 reproduced: {run5['reproduced']} test scores; targets: {len(run5['targets'])}")
    catalogue = features.catalogue(obs)
    catalogue["category_id"] = catalogue["category_id"].map(lambda v: None if pd.isna(v) else str(v))
    snaps = features.channel_snapshots(obs)
    snaps = snaps[snaps["channel_observed_at"] < cutoff]
    derana_subs = snaps.drop_duplicates("channel_id", keep="last").set_index("channel_id")["subscriber_count"]
    peer_subs = pd.Series({c["channel_id"]: c.get("subscriber_count") for c in snap_manifest["channels"]}, dtype="float64")
    videos = peer_videos(frame, with_text=False)
    channels = [*run5["targets"], *peers]
    profile = profiles(catalogue, derana_subs, videos, peer_subs, channels, cutoff)
    similarity = strategies.similarity_matrix(profile)
    matched = matches(similarity, run5["targets"], peers)
    owners = catalogue.set_index("video_id")["channel_id"]
    if not run5["train"].index.isin(owners.index).all() or not run5["test"].index.isin(owners.index).all():
        raise PeerError("a run 5 input row has no channel in the freeze")
    return {"peers": peers, "names": names, "frame": frame, "snap_manifest": snap_manifest, "freeze_manifest": freeze_manifest,
            "cutoff": cutoff, "run5": run5, "run5_dir": run5_dir, "profile": profile, "similarity": similarity,
            "matched": matched, "owners": owners}


def compare(prep: Mapping[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
    names, run5, owners = prep["names"], prep["run5"], prep["owners"]
    log("computing the peer text features and labels")
    labelled, bins = peer_labels(peer_videos(prep["frame"]), names)
    checks, all_effects, all_suggestions = [], [], []
    train_owner = owners.loc[run5["train"].index].to_numpy()
    test_owner = owners.loc[run5["test"].index].to_numpy()
    for number, target in enumerate(run5["targets"], 1):
        matched = prep["matched"][target]
        row = {"target": target, "peers": ", ".join(names[p] for p, _ in matched)}
        if not matched:
            checks.append({**row, "weak": True, "reason": "no similar peer", "train_videos": 0, "newest_videos": 0,
                           "newest_above": 0, "roc_auc": None})
            log(f"target {number}/{len(run5['targets'])}: no similar peer")
            continue
        similarity = dict(matched)
        rows = labelled[labelled["channel_id"].isin(similarity)]
        check = sanity(rows, similarity)
        checks.append({**row, **check})
        log(f"target {number}/{len(run5['targets'])}: {row['peers']}; sanity ROC-AUC "
            f"{'n/a' if check['roc_auc'] is None else format(check['roc_auc'], '.3f')}{' (weak)' if check['weak'] else ''}")
        if check["weak"]:
            continue
        score, categories = fit_peer(rows, similarity)
        peer_rows = peer_design(rows, categories)
        own_train = run5["train"][train_owner == target]
        derana_rows = pd.concat([own_train, run5["test"][test_owner == target]])
        target_practices = practices(own_train)
        model, columns = run5["models"][target], run5["columns"]
        table = effects(target_practices, lambda f: predict(model, columns, f), derana_rows, score, peer_rows)
        all_effects.append(table.assign(target=target))
        all_suggestions.append(suggestions(table, target_practices).assign(target=target))
    return {"bins": bins, "labelled": len(labelled), "sanity": pd.DataFrame(checks),
            "effects": pd.concat(all_effects, ignore_index=True) if all_effects else pd.DataFrame(),
            "suggestions": pd.concat(all_suggestions, ignore_index=True) if all_suggestions else pd.DataFrame()}


def similarity_table(prep: Mapping[str, Any]) -> pd.DataFrame:
    names = prep["names"]
    table = prep["similarity"].loc[prep["run5"]["targets"], prep["peers"]].clip(0, 1).round(3)
    return table.rename(columns=names).rename_axis("target")


def match_table(prep: Mapping[str, Any]) -> pd.DataFrame:
    names, rows = prep["names"], []
    for target in prep["run5"]["targets"]:
        ranked = prep["similarity"].loc[target, prep["peers"]].clip(0, 1).sort_values(ascending=False, kind="stable")
        kept = dict(prep["matched"][target])
        for rank, (peer, s) in enumerate(ranked.head(TOP_PEERS).items(), 1):
            rows.append({"target": target, "rank": rank, "peer": names[peer], "similarity": round(float(s), 6),
                         "matched": peer in kept})
    return pd.DataFrame(rows)


def summary_markdown(prep: Mapping[str, Any], result: Mapping[str, Any]) -> str:
    sanity_rows, picks = result["sanity"], result["suggestions"]
    lines = ["# Peer comparison", "", f"Plan: docs/component_1_peer_plan.md. Targets: {len(prep['run5']['targets'])}; "
             f"peer channels: {len(prep['peers'])}; labelled peer videos: {result['labelled']}.", "",
             *(f"**{note}**" for note in NOTES.values()), "", "## Targets", "",
             "| Target | Matched peers | Sanity ROC-AUC | Weak | Suggestions |", "|---|---|---|---|---|"]
    for row in sanity_rows.itertuples():
        n = int((picks["target"] == row.target).sum()) if len(picks) else 0
        auc = "" if row.roc_auc is None or pd.isna(row.roc_auc) else f"{row.roc_auc:.3f}"
        lines.append(f"| {row.target} | {row.peers or 'no similar peer'} | {auc} | {'yes' if row.weak else 'no'} | {n} |")
    lines += ["", "## Suggestions", ""]
    if len(picks):
        lines += ["| Target | Rank | Practice | Value | Typical | Derana effect | Peer effect |", "|---|---|---|---|---|---|---|"]
        shown = lambda v: "" if v is None or pd.isna(v) else f"{v:g}"
        lines += [f"| {r.target} | {r.rank} | {r.practice} | {shown(r.value)} | {shown(r.typical_value)} | "
                  f"{r.derana_effect:+.3f} | {r.peer_effect:+.3f} |" for r in picks.itertuples()]
    else:
        lines.append("No suggestion: no practice value is \"Works for both\" outside a target's typical bin.")
    return "\n".join(lines) + "\n"


def write_results(prep: Mapping[str, Any], result: Mapping[str, Any], out_dir: Path) -> None:
    out_dir = Path(out_dir)
    check_out_dir(out_dir)
    tmp = out_dir.with_name(f".{out_dir.name}.partial")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    names, profile = prep["names"], prep["profile"]
    shown = lambda index: [names.get(c, c) for c in index]
    pd.concat([profile.set_axis(shown(profile.index)).assign(kind="raw"),
               zscored(profile).set_axis(shown(profile.index)).assign(kind="z")]).rename_axis("channel").to_csv(tmp / "profiles.csv")
    similarity_table(prep).to_csv(tmp / "similarity.csv")
    match_table(prep).to_csv(tmp / "matches.csv", index=False)
    result["bins"].to_csv(tmp / "peer_labels.csv", index=False)
    result["sanity"].to_csv(tmp / "sanity.csv", index=False)
    effects_table = result["effects"]
    effects_table.to_csv(tmp / "effects.csv", index=False)
    (effects_table.groupby(["target", "class"]).size().rename("values").reset_index() if len(effects_table)
     else pd.DataFrame(columns=["target", "class", "values"])).to_csv(tmp / "classes.csv", index=False)
    result["suggestions"].to_csv(tmp / "suggestions.csv", index=False)
    pd.DataFrame([{"peer": names[c], "channel_id": c, "channel_title": next(
        (x.get("channel_title") for x in prep["snap_manifest"]["channels"] if x["channel_id"] == c), None)}
        for c in prep["peers"]]).to_csv(tmp / "peer_key.csv", index=False)
    versions = {p: importlib.metadata.version(p) for p in ("xgboost", "pandas", "numpy", "scikit-learn")}
    run = {"plan": "docs/component_1_peer_plan.md", "notes": NOTES, "key_file": "peer_key.csv (the only file with peer ids)",
           "freeze": {"freeze_id": prep["freeze_manifest"]["freeze_id"], "content_sha256": prep["freeze_manifest"]["content_sha256"],
                      "cutoff_utc": prep["cutoff"].isoformat()},
           "snapshot": {"parquet_sha256": prep["snap_manifest"]["files"]["parquet_sha256"],
                        "content_sha256": prep["snap_manifest"]["content_sha256"], "videos": prep["snap_manifest"]["videos"]},
           "run5": {"git_commit": prep["run5"]["run_json"].get("git_commit"), "reproduced_test_scores": prep["run5"]["reproduced"],
                    "settings": RUN5_SETTINGS},
           "settings": {"window_start_utc": pd.Timestamp(START).tz_convert("UTC").isoformat(), "top_peers": TOP_PEERS,
                        "min_similarity": MIN_SIMILARITY, "bin_days": BIN_DAYS, "first_age": FIRST_AGE,
                        "min_bin_videos": MIN_BIN_VIDEOS, "sanity_min_age": SANITY_MIN_AGE, "newest_bins": list(NEWEST),
                        "min_newest": MIN_NEWEST, "weak_below": WEAK_BELOW, "margin": MARGIN,
                        "max_suggestions": MAX_SUGGESTIONS, "max_depth": MAX_DEPTH, "min_child_weight": MIN_CHILD_WEIGHT,
                        "alpha": ALPHA, "trees": 200, "learning_rate": 0.1, "seed": algorithms.SEED,
                        "peer_inputs": list(PEER_COLUMNS)},
           "counts": {"targets": len(prep["run5"]["targets"]), "peers": len(prep["peers"]),
                      "labelled_peer_videos": result["labelled"],
                      "weak_targets": int(result["sanity"]["weak"].sum()) if len(result["sanity"]) else 0,
                      "suggestions": len(result["suggestions"])},
           "git_commit": freeze.git_commit(), "versions": versions}
    (tmp / "run.json").write_text(json.dumps(run, indent=2, default=str) + "\n", encoding="utf-8")
    (tmp / "summary.md").write_text(summary_markdown(prep, result), encoding="utf-8")
    tmp.rename(out_dir)


def main(argv: Sequence[str] | None = None, *, plan_path: Path | None = None, load_freeze: Callable | None = None,
         run5_dir: Path | None = None, snapshot_dir: Path | None = None, config_path: Path | None = None,
         out_dir: Path | None = None, log: Callable[[str], None] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Peer comparison (docs/component_1_peer_plan.md).")
    parser.add_argument("--dry-run", action="store_true",
                        help="run every check and the matching; print the similarity table and the planned work; "
                             "train nothing, write nothing")
    args = parser.parse_args(argv)
    log = log or (lambda text: print(f"[peers] {text}", flush=True))
    out_dir = Path(out_dir) if out_dir is not None else OUT_DIR
    errors = (PeerError, snapshot.BackfillError, freeze.FreezeError, text_features.TextError)
    try:
        log("checking the plan and the output folder")
        check_plan(Path(plan_path) if plan_path is not None else PLAN)
        check_out_dir(out_dir)
        prep = prepare(load_freeze or freeze.load_frozen, run5_dir, Path(snapshot_dir or snapshot.OUT_DIR),
                       Path(config_path or snapshot.CONFIG_PATH), log)
        print("similarity (profile v2, clipped to 0..1):")
        print(similarity_table(prep).to_string())
        with_peers = [t for t in prep["run5"]["targets"] if prep["matched"][t]]
        if args.dry_run:
            print(f"dry run: all checks passed; nothing trained, nothing written")
            print(f"targets: {len(prep['run5']['targets'])}; with a similar peer: {len(with_peers)}; "
                  f"planned peer model fits: up to {2 * len(with_peers)} (sanity check and final)")
            return 0
        result = compare(prep, log)
        log("writing results")
        write_results(prep, result, out_dir)
    except errors as exc:
        print(f"peer comparison refused: {exc}", file=sys.stderr)
        return 2
    names, picks = prep["names"], result["suggestions"]
    print(f"targets: {len(prep['run5']['targets'])}")
    for target in prep["run5"]["targets"]:
        peers = ", ".join(names[p] for p, _ in prep["matched"][target]) or "no similar peer"
        print(f"  {target}: {peers}")
    weak = result["sanity"].loc[result["sanity"]["weak"], "target"].tolist() if len(result["sanity"]) else []
    print(f"weak or unmatched targets: {len(weak)}")
    for target in prep["run5"]["targets"]:
        n = int((picks["target"] == target).sum()) if len(picks) else 0
        print(f"  {target}: {n} suggestion{'s' if n != 1 else ''}")
    print(f"written to {out_dir.name}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
