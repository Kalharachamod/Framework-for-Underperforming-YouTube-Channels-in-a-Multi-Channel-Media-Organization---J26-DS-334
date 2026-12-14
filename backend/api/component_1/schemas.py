"""Pydantic schemas for the Component 1 dashboard (owned channels only).

Fields mirror the c1.dashboard_* views and, for the predictions, the files written by
research/component_1/modeling/export_dashboard.py. There is deliberately no field for
an organization, cohort, membership role or holdout flag.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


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
    above_baseline: bool
    views_7_days: int
    usual_views_7_days: int
    reasons: list[Reason]


class PredictedVideosResponse(_Strict):
    channel_id: str
    videos: list[PredictedVideo]


class PlanResponse(_Strict):
    channel_id: str
    probability: float
    views_to_beat: int
    days_since_previous_upload: float
    reasons: list[Reason]
    track_record: TrackRecord
    warnings: list[str]


class ErrorBody(_Strict):
    code: str
    message: str


class ErrorResponse(_Strict):
    error: ErrorBody
