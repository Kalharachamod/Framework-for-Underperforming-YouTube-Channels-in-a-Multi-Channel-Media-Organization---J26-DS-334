/**
 * Component 1 dashboard API (owned Derana channels only).
 *
 * Uses the shared client, so the base URL comes from VITE_API_URL. Both endpoints answer
 * `configured: false` when the backend has no Component 1 data access; that is a normal state,
 * not an error. Nothing here invents values: missing numbers stay null and are shown as "—".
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
