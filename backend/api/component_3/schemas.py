"""Response contracts of the Component 3 API (stable field names, explicit optionals).

Channel ids are YouTube channel ids (``UC...``); timestamps are ISO 8601 UTC. No schema has a
field for commenter identifiers (raw or pseudonymized): only aggregate counts are exposed.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- errors ------------------------------------------------------------------------------------

class ErrorDetail(_Model):
    location: str
    message: str


class ErrorBody(_Model):
    code: Literal["not_found", "artifact_unavailable", "invalid_parameter", "storage_unavailable",
                  "timeout", "internal_error"]
    message: str
    details: list[ErrorDetail] | None = None


class ErrorResponse(_Model):
    error: ErrorBody


# --- status ------------------------------------------------------------------------------------

class HealthResponse(_Model):
    status: Literal["ok"] = Field(description="The API process is up. Says nothing about research artifacts.")
    service: str
    version: str
    time: datetime


class SnapshotSummary(_Model):
    snapshot_id: str
    created_at: datetime
    extracted_at: datetime | None
    channels: int
    videos: int
    comments: int
    organization: str | None = Field(None, description="Organization of the snapshot's channels (labelled by a "
                                                          "quick analysis, or inferred from the confirmed lists).")
    quick_analysis: bool = Field(False, description="True for an exploratory quick-analysis snapshot (small sample).")


class ArtifactStatus(_Model):
    name: str
    status: Literal["available", "missing"]
    count: int = Field(description="Number of stored runs / files of this artifact for the snapshot.")
    latest_id: str | None = None
    detail: str | None = None


class ResearchStatusResponse(_Model):
    research_data: Literal["available", "missing"]
    snapshots: list[SnapshotSummary]
    latest_snapshot_id: str | None
    snapshot_id: str | None = Field(description="Snapshot whose artifacts are reported below.")
    artifacts: list[ArtifactStatus]
    note: str


# --- channels ----------------------------------------------------------------------------------

class ChannelSummary(_Model):
    channel_id: str
    channel_name: str | None
    observed_subscriber_count: int | None = Field(None, description="Public count at collection; NULL if hidden.")
    stored_video_count: int | None = None
    unique_commenter_count: int | None = None
    comment_count: int | None = None


class ChannelListResponse(_Model):
    snapshot_id: str
    features_status: Literal["available", "missing"]
    items: list[ChannelSummary]
    total: int


class ChannelDetailResponse(_Model):
    snapshot_id: str
    features_status: Literal["available", "missing"]
    as_of: datetime | None
    channel_id: str
    channel_name: str | None
    description: str | None
    published_at: datetime | None
    observed_subscriber_count: int | None
    observed_view_count: int | None
    observed_api_video_count: int | None
    stored_video_count: int | None
    unique_commenter_count: int | None
    comment_count: int | None
    reply_count: int | None
    avg_comments_per_video: float | None
    active_commenter_count: int | None
    first_interaction_at: datetime | None
    last_interaction_at: datetime | None
    active_days: int | None
    collection_coverage: float | None


class ChannelPair(_Model):
    source_channel_id: str
    destination_channel_id: str
    destination_channel_name: str | None
    shared_commenters: int
    jaccard_similarity: float | None
    directional_overlap_source_to_destination: float | None


class Page(_Model):
    total: int
    limit: int
    offset: int


class ChannelPairListResponse(Page):
    snapshot_id: str
    source_channel_id: str
    items: list[ChannelPair]
    note: str


# --- audience bridge ---------------------------------------------------------------------------

class BridgeExperiment(_Model):
    experiment_id: str
    snapshot_id: str
    created_at: datetime | None
    method_version: str | None
    provisional: bool
    w_diffusion: float
    w_embedding: float
    w_topic: float
    embedding_source: str = Field(description="metapath2vec (primary), hgt (alternative) or none")
    embedding_experiment_id: str | None
    confidence_k: float
    pairs: int | None
    scored_pairs: int | None
    explanation_ids: list[str]
    evaluation_ids: list[str]


class BridgeExperimentListResponse(_Model):
    snapshot_id: str
    items: list[BridgeExperiment]


class BridgeDestination(_Model):
    rank: int | None
    destination_channel_id: str
    destination_channel_name: str | None
    audience_bridge_score: float | None
    diffusion_component: float | None
    embedding_component: float | None
    topic_component: float | None
    confidence_component: float | None
    base_score: float | None
    score_status: str


class BridgeRankingResponse(Page):
    snapshot_id: str
    experiment_id: str
    source_channel_id: str
    source_channel_name: str | None
    include_unscored: bool
    items: list[BridgeDestination]
    note: str


class ScoreBreakdown(_Model):
    raw_diffusion_score: float | None
    normalized_diffusion: float | None
    raw_embedding_similarity: float | None
    normalized_embedding_similarity: float | None
    raw_topic_similarity: float | None
    normalized_topic_similarity: float | None
    w_diffusion: float
    w_embedding: float
    w_topic: float
    embedding_source: str
    diffusion_component: float | None
    embedding_component: float | None
    topic_component: float | None
    base_score: float | None
    shared_commenters: int | None
    evidence_confidence: float | None
    topic_coverage_confidence: float | None
    confidence_component: float | None
    formula: str


class EvidenceSummary(_Model):
    shared_commenters: int | None
    shared_commenter_state: str
    jaccard_similarity: float | None
    directional_overlap_source_to_destination: float | None
    shared_comments_on_source: int | None
    shared_comments_on_destination: int | None
    shared_videos_on_source: int | None
    shared_videos_on_destination: int | None
    source_video_coverage: float | None
    destination_video_coverage: float | None
    video_coverage_state: str
    shared_active_days: int | None
    shared_first_comment_at: datetime | None
    shared_last_comment_at: datetime | None
    temporal_state: str
    topic_similarity: float | None
    topic_state: str
    embedding_similarity: float | None
    embedding_state: str


class ExplanationReason(_Model):
    reason_code: str
    reason_text: str
    criterion: str
    value: float | None
    threshold: float | None


class RankingContext(_Model):
    candidate_destinations: int | None
    scored_destinations: int | None
    score_percentile: float | None
    next_higher_destination_id: str | None
    next_higher_score: float | None
    next_lower_destination_id: str | None
    next_lower_score: float | None


class BridgePairResponse(_Model):
    snapshot_id: str
    experiment_id: str
    source_channel_id: str
    source_channel_name: str | None
    destination_channel_id: str
    destination_channel_name: str | None
    rank: int | None
    audience_bridge_score: float | None
    score_status: str
    score_breakdown: ScoreBreakdown
    explanation_status: Literal["available", "unavailable"]
    explanation_detail: str | None
    explanation_id: str | None
    explanation_config_id: str | None
    explanation_outcome: str | None = Field(None, description="complete | incomplete | reconstruction_mismatch")
    explanation_text: str | None
    evidence_summary: EvidenceSummary | None
    explanation_reasons: list[ExplanationReason]
    uncertainty_notes: list[str]
    ranking_context: RankingContext | None
    note: str


# --- evaluation -------------------------------------------------------------------------------

EvaluationTable = Literal["ranking", "top_k", "temporal_stability", "sparse_robustness", "performance"]
Scalar = float | int | str | bool | None


class EvaluationRun(_Model):
    evaluation_id: str
    snapshot_id: str
    created_at: datetime | None
    methods: dict[str, str] = Field(description="method -> status (ok | unavailable | failed)")
    audience_bridge_experiment_id: str | None
    labels_status: str
    temporal_status: str | None
    sparse_runs: int


class EvaluationRunListResponse(_Model):
    snapshot_id: str
    items: list[EvaluationRun]


class EvaluationRowsResponse(Page):
    evaluation_id: str
    snapshot_id: str
    table: EvaluationTable
    columns: list[str]
    items: list[dict[str, Scalar]]
    note: str


class EvaluationMetadataResponse(_Model):
    evaluation_id: str
    snapshot_id: str
    created_at: datetime | None
    graph_fingerprint: str | None
    as_of: datetime | None
    config: dict[str, Scalar | list[Scalar]]
    methods: dict[str, dict[str, Scalar]]
    proposed_method: dict[str, Scalar]
    labels: dict[str, Scalar | list[Scalar]]
    temporal: dict[str, Scalar]
    sparse_robustness: dict[str, Scalar | list[Scalar]]
    performance: dict[str, Scalar]
    interpretation: str | None
    versions: dict[str, str]


# --- dashboard aggregates -------------------------------------------------------------------------

class DashboardSummary(_Model):
    snapshot_id: str
    extracted_at: datetime | None
    channels: int
    subscribers: int | None = Field(description="Sum of public subscriber counts (channels hiding it excluded).")
    channels_hidden_subscribers: int
    videos: int
    views: int | None = Field(description="Sum of public view counts of the collected videos.")
    likes: int | None
    videos_without_views: int
    public_comments: int | None = Field(description="Sum of public comment counts of the collected videos.")
    collected_comments: int
    unique_commenters: int = Field(description="Distinct pseudonymized commenters (count only).")
    first_video: datetime | None
    last_video: datetime | None
    note: str


class ChannelPerformance(_Model):
    channel_id: str
    channel_name: str | None
    subscriber_count: int | None
    channel_views: int | None
    channel_videos: int | None
    videos: int
    views: int | None
    likes: int | None
    public_comments: int | None
    last_video: datetime | None
    collected_comments: int
    unique_commenters: int


class ChannelPerformanceResponse(_Model):
    snapshot_id: str
    items: list[ChannelPerformance]
    note: str


class TopVideo(_Model):
    video_id: str
    title: str | None
    channel_id: str
    channel_name: str | None
    published_at: datetime | None
    views: int | None
    likes: int | None
    comments: int | None
    duration_seconds: int | None
    thumbnail_url: str
    video_url: str


class TopVideosResponse(_Model):
    snapshot_id: str
    sort: Literal["views", "likes", "comments"]
    items: list[TopVideo]
    note: str


class TimelineSeries(_Model):
    channel_id: str
    channel_name: str | None
    views: list[int | None]
    videos: list[int]
    total_views: int


class ViewsTimelineResponse(_Model):
    snapshot_id: str
    granularity: Literal["week", "month"]
    periods: list[str]
    series: list[TimelineSeries]
    note: str


class OverlapNode(_Model):
    channel_id: str
    channel_name: str | None
    unique_commenters: int


class OverlapEdge(_Model):
    source_channel_id: str
    destination_channel_id: str
    shared_commenters: int
    jaccard_similarity: float | None


class OverlapResponse(_Model):
    snapshot_id: str
    commenters_on_multiple_channels: int = Field(description="Distinct commenters seen on 2+ channels (count only).")
    nodes: list[OverlapNode]
    edges: list[OverlapEdge]
    note: str


class TopicSummary(_Model):
    topic_id: str
    label: str
    videos: int
    share: float | None
    views: int | None
    top_channel_name: str | None


class TopicFlow(_Model):
    channel_id: str
    channel_name: str | None
    topic_id: str
    videos: int


class TopicsResponse(_Model):
    snapshot_id: str
    topic_run_id: str
    items: list[TopicSummary]
    flows: list[TopicFlow] = []
    note: str


class TopBridge(_Model):
    source_channel_id: str
    source_channel_name: str | None
    destination_channel_id: str
    destination_channel_name: str | None
    audience_bridge_score: float | None
    confidence: float | None
    shared_commenters: int | None
    rank: int | None


class TopBridgesResponse(_Model):
    snapshot_id: str
    experiment_id: str
    items: list[TopBridge]
    note: str


# --- research views (graph, topics, all pairs, runs) ------------------------------------------------

Scalar = str | float | int | bool | None


class GraphRelation(_Model):
    relation: str
    source_type: str | None
    target_type: str | None
    derived: bool
    edges: int | None
    weight_definition: str | None


class DegreeBin(_Model):
    label: str
    nodes: int


class DegreeDistribution(_Model):
    node_type: str
    nodes: int
    mean_degree: float | None
    max_degree: int
    bins: list[DegreeBin]


class ChannelConnectivity(_Model):
    channel_id: str
    channel_name: str | None
    connected_channels: int
    shared_commenters_summed: int


class Representation(_Model):
    method: str
    status: Literal["available", "missing"]
    experiment_id: str | None = None
    created_at: datetime | None = None
    role: str | None = None
    dimensions: int | None = None
    coverage_ratio: float | None = None
    validation_passed: bool | None = None
    config: dict[str, Scalar] = Field(default_factory=dict)


class DiffusionSummary(_Model):
    status: Literal["available", "missing"]
    experiment_id: str | None = None
    created_at: datetime | None = None
    alpha: float | None = None
    tolerance: float | None = None
    max_iterations: int | None = None
    directionality: str | None = None
    include_topic_edges: bool | None = None
    include_derived_participation: bool | None = None
    sources: int | None = None
    converged_sources: int | None = None
    iterations_max: int | None = None
    residual_max: float | None = None
    graph_nodes: int | None = None
    graph_edges: int | None = None
    validation_passed: bool | None = None


class GraphSummaryResponse(_Model):
    snapshot_id: str
    built_at: datetime | None
    node_counts: dict[str, int]
    edge_counts: dict[str, int]
    total_nodes: int | None
    total_edges: int | None
    total_edges_excluding_derived: int | None
    commenters_on_multiple_channels: int | None
    channel_pairs_with_shared_commenters: int | None
    relations: list[GraphRelation]
    degree_distribution: list[DegreeDistribution]
    channel_connectivity: list[ChannelConnectivity]
    connected_components: list[int]
    representations: list[Representation]
    diffusion: DiffusionSummary
    note: str


class TopicChannel(_Model):
    channel_id: str
    channel_name: str | None
    profile_available: bool
    usable_videos: int | None
    coverage_ratio: float | None


class TopicCell(_Model):
    source_channel_id: str
    destination_channel_id: str
    topic_similarity: float | None


class TopicSimilarityResponse(_Model):
    snapshot_id: str
    experiment_id: str | None
    created_at: datetime | None
    model: str | None
    n_topics: int | None
    channels: list[TopicChannel]
    cells: list[TopicCell]
    note: str


class BridgePairRow(_Model):
    source_channel_id: str
    source_channel_name: str | None
    destination_channel_id: str
    destination_channel_name: str | None
    rank: int | None
    audience_bridge_score: float | None
    base_score: float | None
    diffusion_component: float | None
    embedding_component: float | None
    topic_component: float | None
    confidence_component: float | None
    evidence_confidence: float | None
    topic_coverage_confidence: float | None
    shared_commenters: int | None
    score_status: str
    topic_similarity: float | None = None   # raw cosine similarity of the two content profiles (symmetric)


class BridgePairsResponse(_Model):
    snapshot_id: str
    experiment_id: str
    items: list[BridgePairRow]
    note: str


class ResearchRun(_Model):
    run_id: str
    kind: str
    method: str
    step: str
    created_at: datetime | None
    validation_passed: bool | None
    config: dict[str, Scalar]


class ResearchRunsResponse(_Model):
    snapshot_id: str
    snapshot_created_at: datetime | None
    snapshot_extracted_at: datetime | None
    row_counts: dict[str, int]
    items: list[ResearchRun]
    note: str


# --- neural models ------------------------------------------------------------------------------------

class EpochRecord(_Model):
    epoch: int
    train_loss: float | None
    valid_loss: float | None
    valid_roc_auc: float | None
    valid_average_precision: float | None


class HgtSplit(_Model):
    kind: str | None = None
    train_edges: float | None = None
    validation_edges: float | None = None
    cutoff: datetime | None = None


class HgtModel(_Model):
    status: Literal["available", "missing"]
    experiment_id: str | None = None
    created_at: datetime | None = None
    role: str | None = None
    config: dict[str, Scalar] = Field(default_factory=dict)
    objective: str | None = None
    negative_sampling: dict[str, Scalar] = Field(default_factory=dict)
    split: HgtSplit | None = None
    node_features: dict[str, list[str]] = Field(default_factory=dict)
    history: list[EpochRecord] = Field(default_factory=list)
    duration_seconds: float | None = None
    dimensions: int | None = None
    coverage_ratio: float | None = None
    validation_passed: bool | None = None


class MetapathWalks(_Model):
    metapath: str
    node_types: list[str]
    start_nodes: float | None
    walks: float | None
    truncated: float | None


class Metapath2VecModel(_Model):
    status: Literal["available", "missing"]
    experiment_id: str | None = None
    created_at: datetime | None = None
    config: dict[str, Scalar] = Field(default_factory=dict)
    metapaths: list[MetapathWalks] = Field(default_factory=list)
    total_walks: float | None = None
    mean_walk_length: float | None = None
    training: dict[str, Scalar] = Field(default_factory=dict)
    dimensions: int | None = None
    coverage_ratio: float | None = None
    validation_passed: bool | None = None


class NeuralModelsResponse(_Model):
    snapshot_id: str
    hgt: HgtModel
    metapath2vec: Metapath2VecModel
    note: str


# --- snapshot comparison ---------------------------------------------------------------------------------

class CompareRun(_Model):
    snapshot_id: str
    experiment_id: str | None
    created_at: datetime | None
    method_version: str | None
    w_diffusion: float | None
    w_embedding: float | None
    w_topic: float | None
    embedding_source: str | None


class CompareRow(_Model):
    source_channel_id: str
    source_channel_name: str | None
    destination_channel_id: str
    destination_channel_name: str | None
    previous_score: float | None
    current_score: float | None
    score_change: float | None
    previous_rank: float | None
    current_rank: float | None
    rank_change: float | None
    previous_confidence: float | None
    current_confidence: float | None
    confidence_change: float | None
    previous_diffusion: float | None
    current_diffusion: float | None
    diffusion_change: float | None
    previous_topic_similarity: float | None
    current_topic_similarity: float | None
    topic_similarity_change: float | None


class CompareResponse(_Model):
    compatible: bool
    reason: str | None
    base: CompareRun | None
    current: CompareRun | None
    same_configuration: bool | None
    items: list[CompareRow]
    note: str


class ChannelIcon(_Model):
    channel_id: str
    icon_url: str


class ChannelIconsResponse(_Model):
    fetched_at: datetime | None
    items: list[ChannelIcon]
    note: str


# --- trust experiments ---------------------------------------------------------------------------

Availability = Literal["available", "missing"]


class SignificantPair(_Model):
    channel_a: str
    channel_a_name: str | None
    channel_b: str
    channel_b_name: str | None
    shared_commenters: int
    expected_shared: float | None
    z_score: float | None
    p_value: float | None
    q_value: float | None
    significant: bool


class SignificanceAfterFilter(_Model):
    experiment_id: str | None
    significant_pairs: int
    same_pairs: bool


class TrustSignificance(_Model):
    status: Availability
    experiment_id: str | None = None
    created_at: datetime | None = None
    filtered: bool | None = None
    samples: int | None = None
    fdr: float | None = None
    pairs_tested: int | None = None
    pairs_sharing: int | None = None
    significant_pairs: int | None = None
    significant_without_correction: int | None = None
    after_filter: SignificanceAfterFilter | None = None
    items: list[SignificantPair] = []


class TrustFilter(_Model):
    status: Availability
    comments_before: int | None = None
    comments_removed: int | None = None
    commenters_before: int | None = None
    commenters_removed: int | None = None
    comments_per_rule: dict[str, int] = {}


class AttackedPair(_Model):
    source_channel_id: str
    source_name: str | None
    destination_channel_id: str
    destination_name: str | None


class AttackResult(_Model):
    method: str
    attack: str
    bots: int
    filtered: bool
    rank_before: float | None
    rank_after: float | None
    best_rank: float | None
    score_after: float | None
    rank_correlation: float | None
    accounts_stopped: float | None


class TrustBotInjection(_Model):
    status: Availability
    experiment_id: str | None = None
    created_at: datetime | None = None
    embedding_settings: str | None = None
    destinations: int | None = None
    targets: list[AttackedPair] = []
    items: list[AttackResult] = []


class LinkPredictionMethod(_Model):
    method: str
    queries: int
    mrr: float | None
    auc: float | None
    hit_at_1: float | None
    hit_at_3: float | None
    ndcg_at_5: float | None
    bridge_minus_method: float | None
    ci_low: float | None
    ci_high: float | None


class TrustLinkPrediction(_Model):
    status: Availability
    experiment_id: str | None = None
    created_at: datetime | None = None
    embedding_settings: str | None = None
    hidden_links: int | None = None
    tuned: dict[str, float | None] = {}
    items: list[LinkPredictionMethod] = []


class TrustResponse(_Model):
    snapshot_id: str
    significance: TrustSignificance
    manipulation_filter: TrustFilter
    bot_injection: TrustBotInjection
    link_prediction: TrustLinkPrediction
    note: str
