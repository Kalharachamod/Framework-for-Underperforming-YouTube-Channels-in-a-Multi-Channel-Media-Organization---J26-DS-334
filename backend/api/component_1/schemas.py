"""Pydantic schemas for the Component 1 dashboard (owned channels only).

Fields mirror the c1.dashboard_* views and, for the predictions, the files written by
research/component_1/modeling/export_dashboard.py. There is deliberately no field for
an organization, cohort, membership role or holdout flag. The holdout test response has
aggregate results and anonymized channel numbers only: no channel id, name or video. The
peer comparison response names Derana channels and peer channels only as "Peer channel A, B, ...".
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Schedule(_Strict):
    local_time: str
    timezone: str
    label: str
    next_run_at: datetime
    basis: Literal["planned"]


class RunInfo(_Strict):
    collection_date: date
    scheduled_for: datetime
    started_at: datetime
    ended_at: datetime | None
    status: str


class CollectionDay(_Strict):
    collection_date: date
    status: str
    channel_snapshots: int
    video_snapshots: int


class Totals(_Strict):
    owned_channels: int
    owned_videos_tracked: int


class CollectionResponse(_Strict):
    configured: bool
    message: str | None
    as_of: datetime | None
    source: str
    schedule: Schedule
    last_run: RunInfo | None
    totals: Totals | None
    days: list[CollectionDay]


class TrendPoint(_Strict):
    day: date
    subscribers: int | None
    views: int | None


class ChannelRow(_Strict):
    channel_id: str
    channel_name: str | None
    observed_at: datetime | None
    subscribers: int | None
    total_views: int | None
    video_count: int | None
    views_per_subscriber: float | None
    previous_observed_at: datetime | None
    subscribers_change: int | None
    views_change: int | None
    videos_tracked: int
    trend: list[TrendPoint]


class ChannelsResponse(_Strict):
    configured: bool
    message: str | None
    as_of: datetime | None
    source: str
    channels: list[ChannelRow]


class StrategyResult(_Strict):
    strategy: str
    test: float
    cold_start: float


class Comparison(_Strict):
    """similarity_weighted minus another strategy, with a 95% interval."""
    evaluation: Literal["test", "cold_start"]
    against: str
    difference: float
    low: float
    high: float


class PeriodTested(_Strict):
    first_day: date
    last_day: date
    videos: int
    above_baseline: int
    channels: int
    channels_in_metric: int


class ResultSummary(_Strict):
    strategies: list[StrategyResult]
    comparisons: list[Comparison]
    test_period: PeriodTested


class Importance(_Strict):
    reason: str
    label: str
    value: float


class TrackRecord(_Strict):
    """Of the test videos with a probability from low to high, how many were above baseline."""
    low: float
    high: float
    videos: int
    above_baseline: int


class Classification(_Strict):
    """The class "above baseline" is given from the threshold on (chosen on the validation period); test metrics."""
    threshold: float
    accuracy: float
    balanced_accuracy: float
    precision: float
    recall: float
    f1: float
    majority_accuracy: float


Level = Literal["High", "Medium", "Low"]


class LevelCheck(_Strict):
    """Validation videos of a confidence level, and how many of them got the right class."""
    level: Level
    videos: int
    correct: int


class Indicators(_Strict):
    """At the 7-day snapshot. Known only after publication; not model inputs."""
    views_per_subscriber: float | None
    views_per_day: float | None
    likes_per_1000_views: float | None
    comments_per_1000_views: float | None


class ChannelIndicators(Indicators):
    """Medians over the channel's videos with a 7-day snapshot."""
    channel_id: str
    channel_name: str
    videos: int


class TestedChannel(_Strict):
    __test__ = False  # not a pytest class

    channel_id: str
    channel_name: str
    test_videos: int
    above_baseline: int
    roc_auc: float | None


class CategoryOption(_Strict):
    category_id: str
    name: str
    videos: int


class PlanChannel(_Strict):
    channel_id: str
    channel_name: str
    training_videos: int
    views_to_beat: int
    typical_gap_days: float
    longest_usual_gap_days: float
    typical_length: int
    usual_length: tuple[int, int]
    typical_hour: int
    videos_per_hour: list[int]
    categories: list[CategoryOption]


class OtherChannel(_Strict):
    channel_id: str
    channel_name: str
    training_videos: int


class PlanOptions(_Strict):
    available: bool
    message: str | None
    channels: list[PlanChannel]
    not_enough_history: list[OtherChannel]


class PredictionsResponse(_Strict):
    freeze_id: str
    data_up_to: date
    summary: ResultSummary
    classification: Classification
    confidence_check: list[LevelCheck]
    indicators: list[ChannelIndicators]
    importance: list[Importance]
    track_record: list[TrackRecord]
    channels: list[TestedChannel]
    plan: PlanOptions


class Reason(_Strict):
    reason: str
    kind: Literal["choice", "history"]
    push: float
    text: str


class PredictedVideo(_Strict):
    video_id: str
    published_at: datetime
    duration_seconds: int | None
    probability: float
    predicted_above: bool
    confidence: Level
    above_baseline: bool
    views_7_days: int
    usual_views_7_days: int
    indicators: Indicators
    reasons: list[Reason]


class PredictedVideosResponse(_Strict):
    channel_id: str
    videos: list[PredictedVideo]


class Opportunity(_Strict):
    """One planned video at its best weekday. `warnings` says why it is outside the channel's usual range."""
    duration_seconds: int
    publish_weekday: int
    publish_hour: int
    category_id: str
    category: str
    probability: float
    confidence: Level
    warnings: list[str]
    reasons: list[Reason]


class OpportunitiesResponse(_Strict):
    """Best first, all predicted above baseline; one row per length, hour and category."""
    channel_id: str
    channel_name: str
    plans_scored: int
    days_since_previous_upload: float
    inside: list[Opportunity]
    outside: list[Opportunity]


class PlanChange(_Strict):
    feature: Literal["length", "hour", "weekday", "gap"]
    label: str
    old: str
    new: str


class PlanSuggestion(_Strict):
    """A changed plan inside the channel's usual range that reaches the threshold: the model's what-if."""
    changes: list[PlanChange]
    probability: float
    gain: float
    confidence: Level
    duration_seconds: int
    publish_hour: int
    publish_weekday: int
    days_since_previous_upload: float


class PlanImprovement(_Strict):
    """How to improve this plan, by the rules of Refinement 1 (method usual_range). The outside_* statuses (a plan
    above the threshold but outside the usual range) are a dashboard addition, not part of the evaluated Refinement 1."""
    status: Literal["suggestions", "already_above", "not_enough_history", "none_reach",
                    "outside_suggestions", "outside_none_reach"]
    message: str
    threshold: float
    best_probability: float | None
    suggestions: list[PlanSuggestion]


class PlanResponse(_Strict):
    channel_id: str
    probability: float
    predicted_above: bool
    confidence: Level
    views_to_beat: int
    days_since_previous_upload: float
    reasons: list[Reason]
    track_record: TrackRecord
    warnings: list[str]
    improvement: PlanImprovement


class HoldoutPeriod(_Strict):
    first_day: date
    last_day: date


class HoldoutInterval(_Strict):
    """An estimate with its 95% percentile interval."""
    estimate: float
    low: float
    high: float


class HoldoutPrimary(HoldoutInterval):
    strategy: Literal["similarity_weighted"]


class HoldoutDifference(HoldoutInterval):
    """similarity_weighted minus `against`, paired."""
    against: Literal["traditional_pooled"]


class DeranaTest(_Strict):
    """The Derana test week, described for comparison, not tested."""
    estimate: float
    channels: int


class HoldoutRule(_Strict):
    """A success rule fixed before any holdout data was read."""
    rule: Literal["generalizes", "similarity_helps"]
    label: str
    criterion: str
    met: bool


class HoldoutStrategy(_Strict):
    strategy: Literal["similarity_weighted", "traditional_pooled", "channel_only"]
    mean_channel_roc_auc: float
    roc_auc: float
    pr_auc: float


class HoldoutClasses(_Strict):
    """Classes at the existing threshold (not re-tuned); the majority class always says "not above baseline"."""
    model: Literal["similarity_weighted", "majority_class"]
    predicted_positive_rate: float
    accuracy: float
    balanced_accuracy: float
    precision: float | None
    recall: float
    f1: float


class HoldoutChannel(_Strict):
    """One unseen channel, by number only. The neighbour is the Derana channel whose saved model scored it."""
    channel: int
    videos: int
    above_baseline: int
    counted: bool
    roc_auc: float | None
    roc_auc_traditional_pooled: float | None
    pr_auc: float | None
    neighbour: str
    similarity: float


class HoldoutRun5Rule(HoldoutInterval):
    """A rule of the holdout run 5, fixed in docs/component_1_run5_plan.md before any run 5 result existed. estimate:
    B's mean per-channel ROC-AUC, B minus A, or B (run 5) minus B (run 4), with its 95% interval."""
    rule: Literal["generalizes_run5", "similarity_helps_run5", "text_helps"]
    label: str
    criterion: str
    met: bool


class HoldoutRun5Warnings(_Strict):
    """Both warnings of the holdout run 5, as written in its results; the page shows them in bold."""
    holdout_seen_before: str
    upload_day_text: str


class HoldoutRun5Metric(_Strict):
    mean_channel_roc_auc: float
    roc_auc: float


class HoldoutRun5Overall(_Strict):
    """B (similarity-weighted) on all holdout videos with the run 5 models and with the run 4 models."""
    run5: HoldoutRun5Metric
    run4: HoldoutRun5Metric


class HoldoutRun5Classes(_Strict):
    """B's classes at the run 5 threshold (Derana validation week, not re-tuned) and the majority class's accuracy."""
    threshold: float
    predicted_positive_rate: float
    accuracy: float
    majority_accuracy: float


class HoldoutRun5Channel(_Strict):
    """One unseen channel by number only, scored by the same neighbour as in the original test. No neighbour name."""
    channel: int
    videos: int
    counted: bool
    roc_auc: float | None
    roc_auc_run4: float | None
    roc_auc_traditional_pooled: float | None


class HoldoutRun5Others(_Strict):
    channels: int
    run5: float | None
    run4: float | None


class HoldoutRun5SmallChannel(_Strict):
    """Exploratory, not pre-registered: the counted channel whose change moves the mean most, its share of the change,
    and the mean of the other counted channels with each run."""
    channel: int
    videos: int
    run5: float
    run4: float
    contribution: float
    gain: float
    others: HoldoutRun5Others
    pre_registered: Literal[False]


class HoldoutRun5(_Strict):
    """The holdout test repeated with the run 5 models: a secondary look at videos seen before. The original result
    stays primary."""
    pre_registered: str
    section: str
    run_git_commit: str
    warnings: HoldoutRun5Warnings
    videos: int
    channels_in_metric: int
    resamples: int
    seed: int
    same_neighbours: Literal[True]
    rules: list[HoldoutRun5Rule]
    overall: HoldoutRun5Overall
    classes: HoldoutRun5Classes
    channels: list[HoldoutRun5Channel]
    small_channel: HoldoutRun5SmallChannel | None


class HoldoutResponse(_Strict):
    export_id: str
    training_freeze: str
    run_git_commit: str
    pre_registered: str
    period: HoldoutPeriod
    profile_before: date
    channels_in_export: int
    channels_scored: int
    channels_in_metric: int
    videos: int
    above_baseline: int
    threshold: float
    resamples: int
    seed: int
    primary: HoldoutPrimary
    derana_test: DeranaTest
    difference: HoldoutDifference
    rules: list[HoldoutRule]
    strategies: list[HoldoutStrategy]
    classification: list[HoldoutClasses]
    f1_all_positive: float
    channels: list[HoldoutChannel]
    # Only if the export has the holdout run 5; left out of the answer otherwise (the route excludes unset fields).
    run5: HoldoutRun5 | None = None


class Run5Warnings(_Strict):
    """Both warnings of run 5, as written in its results; every report shows them."""
    test_week_reused: str
    upload_day_text: str


class Run5Primary(_Strict):
    """Run 5 minus run 4, XGBoost similarity_weighted, mean per-channel ROC-AUC, paired bootstrap on the same videos.
    `met`: "Text-style features help", the pre-registered rule (interval entirely above 0)."""
    strategy: Literal["similarity_weighted"]
    run5: float
    run4: float
    difference: float
    low: float
    high: float
    channels: int
    videos: int
    resamples: int
    seed: int
    met: bool


class Run5Metrics(_Strict):
    mean_channel_roc_auc: float
    roc_auc: float
    pr_auc: float


class Run5Strategy(_Strict):
    strategy: Literal["similarity_weighted", "channel_only", "traditional_pooled"]
    run5: Run5Metrics
    run4: Run5Metrics


class Run5Comparison(_Strict):
    """Run 5 similarity_weighted minus `against`, paired; described, not tested."""
    against: Literal["traditional_pooled", "channel_only"]
    difference: float
    low: float
    high: float


class Run5Feature(_Strict):
    feature: str
    label: str
    text: bool
    value: float


class Run5Shap(_Strict):
    text_share: float
    top: list[Run5Feature]


class Run5Response(_Strict):
    """Run 5 (text-style features), an added experiment beside run 4. Aggregate results only: no video, score or text."""
    freeze_id: str
    run_git_commit: str
    plan: str
    train_videos: int
    test_videos: int
    text_features: int
    warnings: Run5Warnings
    primary: Run5Primary
    strategies: list[Run5Strategy]
    comparisons: list[Run5Comparison]
    shap: Run5Shap


class Run5PlanRequest(_Strict):
    """A planned video for the run 5 estimate: the inputs of GET /predictions/plan plus its text. The title and
    description are only turned into the 20 text-style features: never logged, stored, cached or returned. A field
    left blank (white space only, or no tag count) takes the channel's typical values, like the gap; at least one
    must be filled. A tag count of 0 means no tags."""
    channel_id: str = Field(min_length=1, max_length=64)
    duration_seconds: int = Field(ge=1, le=43_200)
    category_id: str = Field(pattern=r"^\d{1,3}$")
    publish_weekday: int = Field(ge=0, le=6, description="0 = Monday, Asia/Colombo")
    publish_hour: int = Field(ge=0, le=23, description="Asia/Colombo")
    days_since_previous_upload: float | None = Field(default=None, ge=0, le=365,
                                                     description="the channel's typical gap if left out")
    title: str = Field(default="", max_length=100, description="YouTube allows up to 100 characters")
    description: str = Field(default="", max_length=5000, description="YouTube allows up to 5,000")
    tag_count: int | None = Field(default=None, ge=0, le=500, description="the channel's typical count if left out")

    @model_validator(mode="after")
    def _some_text(self) -> "Run5PlanRequest":
        if not (self.title.strip() or self.description.strip() or self.tag_count is not None):
            raise ValueError("fill in a title, a description or a number of tags")  # quotes nothing
        return self


class Run5PlanReason(_Strict):
    """One text group of the run 5 model (SHAP, log-odds), in counts only: never any part of the text.
    `typical`: the field was left blank and the channel's typical values were used."""
    reason: Literal["title", "description", "tags"]
    label: str
    push: float
    typical: bool
    text: str


class Run5PlanResponse(_Strict):
    """The run 5 estimate of a planned video, classed at the run 5 threshold, with the run 5 track record on the
    reused test week (`track_record_note` says so). No field for the text."""
    channel_id: str
    probability: float
    predicted_above: bool
    threshold: float
    days_since_previous_upload: float
    reasons: list[Run5PlanReason]
    track_record: TrackRecord
    track_record_note: str


PeerName = Annotated[str, Field(pattern=r"^Peer channel [A-Z]{1,2}$")]
PeerVerdict = Literal["Works for both", "Peer only", "Avoid", "Unclear"]
PeerPractice = Literal[
    "length", "hour", "weekday", "gap", "title_chars", "title_words", "title_has_digit", "title_question_count",
    "title_exclamation_count", "title_emoji_count", "title_upper_share_latin", "title_sinhala_share", "title_latin_share",
    "title_tamil_share", "title_separator_count", "title_hashtag_count", "description_chars", "description_lines",
    "description_url_count", "description_hashtag_count", "description_has_timestamps", "description_is_empty", "tag_count"]


class PeerNotes(_Strict):
    """The four notes of the peer comparison, as written in its results; the page shows them in bold."""
    causal: str
    label: str
    text: str
    peers: str


class PeerCounts(_Strict):
    targets: int
    matched: int
    compared: int
    peers: int
    labelled_peer_videos: int
    suggestions: int


class PeerSettings(_Strict):
    top_peers: int
    min_similarity: float
    weak_below: float
    min_newest: int
    margin: float
    max_suggestions: int


class PeerCandidate(_Strict):
    """One of the target's three most similar peer channels, named by letter only; `matched` at similarity 0.5 or more."""
    rank: int
    peer: PeerName
    similarity: float
    matched: bool


class PeerCheck(_Strict):
    """The peer model check: trained on older peer videos, ROC-AUC on the newest two weeks; null without a peer."""
    train_videos: int
    newest_videos: int
    newest_above: int
    roc_auc: float | None
    weak: bool
    reason: str


class PeerClasses(_Strict):
    works_for_both: int
    peer_only: int
    avoid: int
    unclear: int


class PeerNote(_Strict):
    """An exploratory note on one suggestion, written after the results were known: never a claim."""
    kind: Literal["content_type", "near_typical"]
    pre_registered: Literal[False]
    text: str


class PeerSuggestion(_Strict):
    """A practice value that is "Works for both" outside the channel's typical bin. Effects are mean differences of
    predicted chance on two different labels: compared by direction only."""
    rank: int
    practice: PeerPractice
    label: str
    value: float
    typical: float
    value_text: str
    typical_text: str
    text: str
    derana_effect: float
    peer_effect: float
    verdict: Literal["Works for both"]
    note: PeerNote | None


class PeerEffect(_Strict):
    practice: PeerPractice
    label: str
    value: float
    value_text: str
    typical_bin: bool
    derana_effect: float
    peer_effect: float
    verdict: PeerVerdict


class PeerChannel(_Strict):
    """One Derana channel, by name. `classes` is null and the lists are empty unless the peer check passed."""
    channel_name: str
    status: Literal["compared", "no_similar_peer", "weak"]
    candidates: list[PeerCandidate]
    check: PeerCheck
    classes: PeerClasses | None
    suggestions: list[PeerSuggestion] = Field(max_length=3)
    effects: list[PeerEffect]
    # The comparison's quintile bin edges of the text practices, for "Plan a video": a value falls in bin b when b
    # edges are at or below it. Empty unless the peer check passed (and in a peers.json exported before the field).
    quintile_edges: dict[Literal["title_chars", "description_chars", "description_lines", "tag_count"],
                         list[float]] = Field(default_factory=dict, max_length=4)


class PeersResponse(_Strict):
    """The peer comparison (correlational, not causal). Derana channels by name; peer channels only as "Peer channel A,
    B, ..."; no field for a channel id, a video or any text of a video."""
    plan: str
    run_git_commit: str
    freeze_id: str
    notes: PeerNotes
    counts: PeerCounts
    settings: PeerSettings
    channels: list[PeerChannel]


class ErrorBody(_Strict):
    code: str
    message: str


class ErrorResponse(_Strict):
    error: ErrorBody
