/**
 * Component 1 dashboard API (owned Derana channels only).
 *
 * Uses the shared client, so the base URL comes from VITE_API_URL. /collection and /channels answer
 * `configured: false` when the backend has no Component 1 data access; that is a normal state,
 * not an error. /predictions* serve the saved results of the final run and need no database. Nothing here invents values: missing numbers stay null and are shown as "—".
 */
import { getJson, hasKeys, isList } from "../../services/apiClient";

const BASE = "/api/v1/component-1";

export interface Schedule {
  local_time: string;
  timezone: string;
  label: string;
  next_run_at: string;
  basis: "planned";
}

export interface RunInfo {
  collection_date: string;
  scheduled_for: string;
  started_at: string;
  ended_at: string | null;
  status: string;
}

export interface CollectionDay {
  collection_date: string;
  status: string;
  channel_snapshots: number;
  video_snapshots: number;
}

export interface CollectionResponse {
  configured: boolean;
  message: string | null;
  as_of: string | null;
  source: string;
  schedule: Schedule;
  last_run: RunInfo | null;
  totals: { owned_channels: number; owned_videos_tracked: number } | null;
  days: CollectionDay[];
}

export interface TrendPoint {
  day: string;
  subscribers: number | null;
  views: number | null;
}

export interface ChannelRow {
  channel_id: string;
  channel_name: string | null;
  observed_at: string | null;
  subscribers: number | null;
  total_views: number | null;
  video_count: number | null;
  views_per_subscriber: number | null;
  previous_observed_at: string | null;
  subscribers_change: number | null;
  views_change: number | null;
  videos_tracked: number;
  trend: TrendPoint[];
}

export interface ChannelsResponse {
  configured: boolean;
  message: string | null;
  as_of: string | null;
  source: string;
  channels: ChannelRow[];
}

const COMMON = ["configured", "message", "as_of", "source"];

function isCollection(data: unknown): data is CollectionResponse {
  return hasKeys(data, [...COMMON, "schedule", "last_run", "totals", "days"])
    && typeof data.configured === "boolean"
    && hasKeys(data.schedule, ["label", "next_run_at", "basis"])
    && isList(data.days);
}

function isChannels(data: unknown): data is ChannelsResponse {
  return hasKeys(data, [...COMMON, "channels"])
    && typeof data.configured === "boolean"
    && isList(data.channels)
    && data.channels.every((c) => hasKeys(c, ["channel_id", "subscribers", "total_views", "trend"]) && isList(c.trend));
}

export function getCollection(signal?: AbortSignal): Promise<CollectionResponse> {
  return getJson(`${BASE}/collection`, {}, isCollection, signal);
}

export function getChannels(signal?: AbortSignal): Promise<ChannelsResponse> {
  return getJson(`${BASE}/channels`, {}, isChannels, signal);
}

// Predictions ----------------------------------------------------------------------------------

export interface Reason {
  reason: string;
  kind: "choice" | "history";
  push: number;
  text: string;
}

/** Of the test videos with a probability from `low` to `high`, how many were really above baseline. */
export interface TrackRecord {
  low: number;
  high: number;
  videos: number;
  above_baseline: number;
}

export interface TestedChannel {
  channel_id: string;
  channel_name: string;
  test_videos: number;
  above_baseline: number;
  roc_auc: number | null;
}

export interface PlanChannel {
  channel_id: string;
  channel_name: string;
  training_videos: number;
  views_to_beat: number;
  typical_gap_days: number;
  typical_length: number;
  typical_hour: number;
  categories: { category_id: string; name: string; videos: number }[];
}

export interface PlanOptions {
  available: boolean;
  message: string | null;
  channels: PlanChannel[];
  not_enough_history: { channel_id: string; channel_name: string; training_videos: number }[];
}

export interface PredictionsResponse {
  freeze_id: string;
  data_up_to: string;
  summary: {
    strategies: { strategy: string; test: number; cold_start: number }[];
    comparisons: { evaluation: "test" | "cold_start"; against: string; difference: number; low: number; high: number }[];
    test_period: { first_day: string; last_day: string; videos: number; above_baseline: number; channels: number; channels_in_metric: number };
  };
  importance: { reason: string; label: string; value: number }[];
  track_record: TrackRecord[];
  channels: TestedChannel[];
  plan: PlanOptions;
}

export interface PredictedVideo {
  video_id: string;
  published_at: string;
  duration_seconds: number | null;
  probability: number;
  above_baseline: boolean;
  views_7_days: number;
  usual_views_7_days: number;
  reasons: Reason[];
}

export interface PlanQuery {
  channel_id: string;
  duration_seconds: number;
  category_id: string;
  publish_weekday: number;
  publish_hour: number;
  /** Left out: the backend uses the channel's typical gap. */
  days_since_previous_upload?: number;
}

export interface PlanResponse {
  channel_id: string;
  probability: number;
  views_to_beat: number;
  days_since_previous_upload: number;
  reasons: Reason[];
  track_record: TrackRecord;
  warnings: string[];
}

function isPredictions(data: unknown): data is PredictionsResponse {
  return hasKeys(data, ["data_up_to", "summary", "importance", "track_record", "channels", "plan"])
    && hasKeys(data.summary, ["strategies", "comparisons", "test_period"])
    && isList(data.importance) && isList(data.track_record) && isList(data.channels)
    && hasKeys(data.plan, ["available", "channels", "not_enough_history"]);
}

function isVideos(data: unknown): data is { channel_id: string; videos: PredictedVideo[] } {
  return hasKeys(data, ["channel_id", "videos"]) && isList(data.videos)
    && data.videos.every((v) => hasKeys(v, ["video_id", "probability", "above_baseline", "reasons"]) && isList(v.reasons));
}

function isPlan(data: unknown): data is PlanResponse {
  return hasKeys(data, ["probability", "views_to_beat", "reasons", "track_record", "warnings"])
    && typeof data.probability === "number" && isList(data.reasons) && isList(data.warnings);
}

export function getPredictions(signal?: AbortSignal): Promise<PredictionsResponse> {
  return getJson(`${BASE}/predictions`, {}, isPredictions, signal);
}

export function getPredictedVideos(channelId: string, signal?: AbortSignal) {
  return getJson(`${BASE}/predictions/videos`, { channel_id: channelId }, isVideos, signal);
}

export function getPlan(query: PlanQuery, signal?: AbortSignal): Promise<PlanResponse> {
  return getJson(`${BASE}/predictions/plan`, { ...query }, isPlan, signal);
}
