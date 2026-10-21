"""Pydantic schemas for the Component 1 dashboard (owned channels only).

Fields mirror the c1.dashboard_* views. There is deliberately no field for an
organization, cohort, membership role or holdout flag.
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


class ErrorBody(_Strict):
    code: str
    message: str


class ErrorResponse(_Strict):
    error: ErrorBody
