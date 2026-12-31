/**
 * Component 1 dashboard API (owned Derana channels only).
 *
 * Uses the shared client, so the base URL comes from VITE_API_URL. /collection and /channels answer
 * `configured: false` when the backend has no Component 1 data access; that is a normal state,
 * not an error. /predictions* serve the saved results of the final run and need no database. Nothing here invents values: missing numbers stay null and are shown as "—".
 */
import { API_BASE_URL, ApiError, type ApiErrorCode, getJson, hasKeys, isList, REQUEST_TIMEOUT_MS, type Validator } from "../../services/apiClient";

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

export type Level = "High" | "Medium" | "Low";

/** At the 7-day snapshot: known only after publishing, not model inputs. Null where a count is missing. */
export interface Indicators {
  views_per_subscriber: number | null;
  views_per_day: number | null;
  likes_per_1000_views: number | null;
  comments_per_1000_views: number | null;
}

export interface ChannelIndicators extends Indicators {
  channel_id: string;
  channel_name: string;
  videos: number;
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
  /** The threshold was chosen on the validation period; the metrics are of the test period. */
  classification: { threshold: number; accuracy: number; balanced_accuracy: number; precision: number; recall: number; f1: number; majority_accuracy: number };
  /** Validation videos per confidence level, and how many got the right class. */
  confidence_check: { level: Level; videos: number; correct: number }[];
  indicators: ChannelIndicators[];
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
  predicted_above: boolean;
  confidence: Level;
  above_baseline: boolean;
  views_7_days: number;
  usual_views_7_days: number;
  indicators: Indicators;
  reasons: Reason[];
}

/** A planned video at its best weekday. `warnings` says why it is outside the channel's usual range. */
export interface Opportunity {
  duration_seconds: number;
  publish_weekday: number;
  publish_hour: number;
  category_id: string;
  category: string;
  probability: number;
  confidence: Level;
  warnings: string[];
  reasons: Reason[];
}

export interface OpportunitiesResponse {
  channel_id: string;
  channel_name: string;
  plans_scored: number;
  days_since_previous_upload: number;
  inside: Opportunity[];
  outside: Opportunity[];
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

/** One changed choice of a suggestion, as text: "18:00–18:59" -> "20:00–20:59". */
export interface PlanChange {
  feature: "length" | "hour" | "weekday" | "gap";
  label: string;
  old: string;
  new: string;
}

/** A changed plan inside the channel's usual range that reaches the threshold: the model's what-if. */
export interface PlanSuggestion {
  changes: PlanChange[];
  probability: number;
  gain: number;
  confidence: Level;
  duration_seconds: number;
  publish_hour: number;
  publish_weekday: number;
  days_since_previous_upload: number;
}

/** "How to improve this plan", by the rules of Refinement 1. The outside_* statuses (above the threshold but outside
 * the usual range) are a dashboard addition, not part of the evaluated Refinement 1. */
export interface PlanImprovement {
  status: "suggestions" | "already_above" | "not_enough_history" | "none_reach" | "outside_suggestions" | "outside_none_reach";
  message: string;
  threshold: number;
  best_probability: number | null;
  suggestions: PlanSuggestion[];
}

export interface PlanResponse {
  channel_id: string;
  probability: number;
  predicted_above: boolean;
  confidence: Level;
  views_to_beat: number;
  days_since_previous_upload: number;
  reasons: Reason[];
  track_record: TrackRecord;
  warnings: string[];
  improvement: PlanImprovement;
}

function isPredictions(data: unknown): data is PredictionsResponse {
  return hasKeys(data, ["data_up_to", "summary", "classification", "confidence_check", "indicators", "importance", "track_record", "channels", "plan"])
    && hasKeys(data.summary, ["strategies", "comparisons", "test_period"])
    && hasKeys(data.classification, ["threshold", "accuracy", "majority_accuracy"])
    && isList(data.confidence_check) && isList(data.indicators) && isList(data.importance) && isList(data.track_record) && isList(data.channels)
    && hasKeys(data.plan, ["available", "channels", "not_enough_history"]);
}

function isVideos(data: unknown): data is { channel_id: string; videos: PredictedVideo[] } {
  return hasKeys(data, ["channel_id", "videos"]) && isList(data.videos)
    && data.videos.every((v) => hasKeys(v, ["video_id", "probability", "predicted_above", "confidence", "above_baseline", "indicators", "reasons"]) && isList(v.reasons));
}

function isOpportunities(data: unknown): data is OpportunitiesResponse {
  const rows = (list: unknown) => isList(list)
    && list.every((o) => hasKeys(o, ["duration_seconds", "probability", "confidence", "warnings", "reasons"]) && isList(o.reasons));
  return hasKeys(data, ["channel_id", "plans_scored", "inside", "outside"]) && rows(data.inside) && rows(data.outside);
}

function isPlan(data: unknown): data is PlanResponse {
  return hasKeys(data, ["probability", "predicted_above", "confidence", "views_to_beat", "reasons", "track_record", "warnings", "improvement"])
    && typeof data.probability === "number" && isList(data.reasons) && isList(data.warnings)
    && hasKeys(data.improvement, ["status", "message", "best_probability", "suggestions"]) && isList(data.improvement.suggestions)
    && data.improvement.suggestions.every((s) => hasKeys(s, ["changes", "probability", "confidence"]) && isList(s.changes));
}

// Run 5: text-style features, an added experiment beside run 4 -------------------------------

export interface Run5Metrics {
  mean_channel_roc_auc: number;
  roc_auc: number;
  pr_auc: number;
}

/** Run 4 with 20 text-style features of the title, description and tags added. Aggregate results only; every other
 * result of the Predictions page stays run 4. */
export interface Run5Response {
  freeze_id: string;
  run_git_commit: string;
  plan: string;
  train_videos: number;
  test_videos: number;
  text_features: number;
  /** Shown with every run 5 number. */
  warnings: { test_week_reused: string; upload_day_text: string };
  /** Run 5 minus run 4, similarity-weighted, mean ROC-AUC per channel; `met`: the pre-registered rule. */
  primary: { strategy: "similarity_weighted"; run5: number; run4: number; difference: number; low: number; high: number;
    channels: number; videos: number; resamples: number; seed: number; met: boolean };
  strategies: { strategy: "similarity_weighted" | "channel_only" | "traditional_pooled"; run5: Run5Metrics; run4: Run5Metrics }[];
  /** Run 5 similarity-weighted minus `against`, paired; described, not tested. */
  comparisons: { against: "traditional_pooled" | "channel_only"; difference: number; low: number; high: number }[];
  shap: { text_share: number; top: { feature: string; label: string; text: boolean; value: number }[] };
}

function isRun5(data: unknown): data is Run5Response {
  const metrics = (v: unknown) => hasKeys(v, ["mean_channel_roc_auc", "roc_auc", "pr_auc"]);
  return hasKeys(data, ["warnings", "primary", "strategies", "comparisons", "shap", "test_videos"])
    && hasKeys(data.warnings, ["test_week_reused", "upload_day_text"])
    && typeof data.warnings.test_week_reused === "string" && typeof data.warnings.upload_day_text === "string"
    && hasKeys(data.primary, ["run5", "run4", "difference", "low", "high", "met"]) && typeof data.primary.met === "boolean"
    && isList(data.strategies) && data.strategies.every((s) => hasKeys(s, ["strategy", "run5", "run4"]) && metrics(s.run5) && metrics(s.run4))
    && isList(data.comparisons) && hasKeys(data.shap, ["text_share", "top"]) && isList(data.shap.top);
}

export function getRun5(signal?: AbortSignal): Promise<Run5Response> {
  return getJson(`${BASE}/predictions/run5`, {}, isRun5, signal);
}

/** A planned video with its text, for the run 5 estimate. A blank title or description, or a left-out tag count,
 * uses the channel's typical value on the server. The text exists only in this object and the request body. */
export interface Run5PlanQuery extends PlanQuery {
  title: string;
  description: string;
  tag_count?: number;
}

/** One text group of the run 5 model, in counts only; `typical`: the field was blank and the channel's typical
 * value was used. */
export interface Run5PlanReason {
  reason: "title" | "description" | "tags";
  label: string;
  push: number;
  typical: boolean;
  text: string;
}

/** The run 5 estimate of a planned video, classed at the run 5 threshold. No field holds the text. */
export interface Run5PlanResponse {
  channel_id: string;
  probability: number;
  predicted_above: boolean;
  threshold: number;
  days_since_previous_upload: number;
  reasons: Run5PlanReason[];
  /** Run 5 on the reused test week; `track_record_note` says so. */
  track_record: TrackRecord;
  track_record_note: string;
}

function isRun5Plan(data: unknown): data is Run5PlanResponse {
  return hasKeys(data, ["probability", "predicted_above", "threshold", "reasons", "track_record", "track_record_note"])
    && typeof data.probability === "number" && typeof data.predicted_above === "boolean" && typeof data.threshold === "number"
    && typeof data.track_record_note === "string" && hasKeys(data.track_record, ["low", "high", "videos", "above_baseline"])
    && isList(data.reasons) && data.reasons.every((r) => hasKeys(r, ["reason", "push", "typical", "text"]) && typeof r.typical === "boolean");
}

const POST_ERROR_CODES = new Set<ApiErrorCode>(["not_found", "invalid_parameter", "storage_unavailable", "timeout", "internal_error"]);

function postError(status: number): ApiError {
  if (status === 404) return new ApiError("not_found", "The requested research resource does not exist.", status);
  if (status === 422 || status === 400) return new ApiError("invalid_parameter", "The plan was not accepted: a field is invalid.", status);
  if (status === 504 || status === 408) return new ApiError("timeout", "The research API did not respond in time.", status);
  if (status >= 500) return new ApiError("internal_error", "The research API could not process the request.", status);
  return new ApiError("http_error", `The research API answered with an unexpected status (${status}).`, status);
}

/** POST a JSON body (Component 1 only; the shared client is GET only). Unlike getJson, nothing is shared or kept
 * between calls: the body may hold a planner's text, so it is sent once, with no browser cache, no credentials and no
 * referrer, and it is never logged or put in a URL. Every failure becomes an ApiError with a fixed message. */
async function postJson<T>(path: string, body: unknown, validate: Validator<T>, signal?: AbortSignal): Promise<T> {
  if (signal?.aborted) throw new ApiError("aborted", "Request cancelled.");
  const controller = new AbortController();
  const cancel = () => controller.abort();
  signal?.addEventListener("abort", cancel, { once: true });
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, REQUEST_TIMEOUT_MS);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify(body),
      signal: controller.signal, cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer",
    });
  } catch {
    if (timedOut) throw new ApiError("timeout", "The research API did not respond in time.");
    if (signal?.aborted) throw new ApiError("aborted", "Request cancelled.");
    throw new ApiError("network_error", "The research API could not be reached. Is the backend running?");
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", cancel);
  }
  let data: unknown = null;
  try {
    data = JSON.parse(await response.text());
  } catch {
    if (response.ok) throw new ApiError("invalid_response", "The API returned a response that is not valid JSON.", response.status);
  }
  if (!response.ok) {
    const err = (data as { error?: { code?: string; message?: string } } | null)?.error;
    // The API's own messages for this route never quote the text; validation errors name the field only.
    if (err?.code && POST_ERROR_CODES.has(err.code as ApiErrorCode) && err.message) throw new ApiError(err.code as ApiErrorCode, err.message, response.status);
    throw postError(response.status);
  }
  if (!validate(data)) throw new ApiError("invalid_response", "The API response did not have the expected structure.");
  return data;
}

/** The run 5 estimate of a planned video with its title, description and number of tags (an added experiment). */
export function postPlanRun5(query: Run5PlanQuery, signal?: AbortSignal): Promise<Run5PlanResponse> {
  return postJson(`${BASE}/predictions/plan/run5`, query, isRun5Plan, signal);
}

// Holdout validation ---------------------------------------------------------------------------

/** One unseen channel, by number only. `neighbour` is the Derana channel whose saved model scored it. */
export interface HoldoutChannel {
  channel: number;
  videos: number;
  above_baseline: number;
  /** In the primary metric: at least 10 scored videos and both classes. */
  counted: boolean;
  roc_auc: number | null;
  roc_auc_traditional_pooled: number | null;
  pr_auc: number | null;
  neighbour: string;
  similarity: number;
}

export interface HoldoutInterval {
  estimate: number;
  low: number;
  high: number;
}

/** One unseen channel in the holdout run 5, by number only; scored by the same neighbour as in the original test. */
export interface HoldoutRun5Channel {
  channel: number;
  videos: number;
  counted: boolean;
  /** B (similarity-weighted) with the run 5 models, B with the run 4 models, A (traditional pooling) with run 5. */
  roc_auc: number | null;
  roc_auc_run4: number | null;
  roc_auc_traditional_pooled: number | null;
}

/** Exploratory, not pre-registered: the counted channel that moves the mean most, and the other counted channels. */
export interface HoldoutRun5SmallChannel {
  channel: number;
  videos: number;
  run5: number;
  run4: number;
  /** Its change divided by the number of counted channels: its share of the change of the mean. */
  contribution: number;
  gain: number;
  others: { channels: number; run5: number | null; run4: number | null };
  pre_registered: false;
}

/** The holdout test repeated with the run 5 models: a secondary look at videos seen before; the original stays primary. */
export interface HoldoutRun5 {
  pre_registered: string;
  section: string;
  run_git_commit: string;
  warnings: { holdout_seen_before: string; upload_day_text: string };
  videos: number;
  channels_in_metric: number;
  resamples: number;
  seed: number;
  same_neighbours: true;
  rules: (HoldoutInterval & { rule: "generalizes_run5" | "similarity_helps_run5" | "text_helps"; label: string; criterion: string;
    met: boolean })[];
  overall: Record<"run5" | "run4", { mean_channel_roc_auc: number; roc_auc: number }>;
  classes: { threshold: number; predicted_positive_rate: number; accuracy: number; majority_accuracy: number };
  channels: HoldoutRun5Channel[];
  small_channel: HoldoutRun5SmallChannel | null;
}

/** The holdout test (Refinement 3): saved run 4 models on channels they never saw, scored once. Aggregate results
 * and anonymized channel rows only. */
export interface HoldoutResponse {
  export_id: string;
  training_freeze: string;
  run_git_commit: string;
  pre_registered: string;
  period: { first_day: string; last_day: string };
  profile_before: string;
  channels_in_export: number;
  channels_scored: number;
  channels_in_metric: number;
  videos: number;
  above_baseline: number;
  threshold: number;
  resamples: number;
  seed: number;
  primary: HoldoutInterval & { strategy: "similarity_weighted" };
  /** Described for comparison, not tested. */
  derana_test: { estimate: number; channels: number };
  difference: HoldoutInterval & { against: "traditional_pooled" };
  rules: { rule: "generalizes" | "similarity_helps"; label: string; criterion: string; met: boolean }[];
  strategies: { strategy: "similarity_weighted" | "traditional_pooled" | "channel_only"; mean_channel_roc_auc: number; roc_auc: number; pr_auc: number }[];
  classification: { model: "similarity_weighted" | "majority_class"; predicted_positive_rate: number; accuracy: number;
    balanced_accuracy: number; precision: number | null; recall: number; f1: number }[];
  f1_all_positive: number;
  channels: HoldoutChannel[];
  /** Only if the export has the holdout run 5. */
  run5?: HoldoutRun5;
}

const isInterval = (v: unknown) => hasKeys(v, ["estimate", "low", "high"]) && typeof v.estimate === "number";

function isHoldoutRun5(data: unknown): data is HoldoutRun5 {
  return hasKeys(data, ["warnings", "rules", "overall", "classes", "channels", "small_channel"])
    && hasKeys(data.warnings, ["holdout_seen_before", "upload_day_text"])
    && isList(data.rules) && data.rules.every((r) => isInterval(r) && hasKeys(r, ["rule", "label", "criterion", "met"]) && typeof r.met === "boolean")
    && hasKeys(data.overall, ["run5", "run4"]) && hasKeys(data.classes, ["threshold", "predicted_positive_rate", "accuracy", "majority_accuracy"])
    && isList(data.channels) && data.channels.every((c) => hasKeys(c, ["channel", "videos", "counted", "roc_auc", "roc_auc_run4"]))
    && (data.small_channel === null || hasKeys(data.small_channel, ["channel", "videos", "run5", "run4", "contribution", "gain", "others"]));
}

function isHoldout(data: unknown): data is HoldoutResponse {
  return hasKeys(data, ["period", "channels_in_export", "channels_in_metric", "videos", "primary", "derana_test", "difference", "rules",
    "strategies", "classification", "channels"])
    && isInterval(data.primary) && isInterval(data.difference) && hasKeys(data.derana_test, ["estimate", "channels"])
    && isList(data.rules) && data.rules.every((r) => hasKeys(r, ["label", "criterion", "met"]) && typeof r.met === "boolean")
    && isList(data.strategies) && isList(data.classification)
    && isList(data.channels) && data.channels.every((c) => hasKeys(c, ["channel", "videos", "counted", "roc_auc", "neighbour", "similarity"]))
    && (data.run5 === undefined || data.run5 === null || isHoldoutRun5(data.run5));
}

export function getHoldout(signal?: AbortSignal): Promise<HoldoutResponse> {
  return getJson(`${BASE}/holdout`, {}, isHoldout, signal);
}

// Peer comparison ------------------------------------------------------------------------------

export type PeerVerdict = "Works for both" | "Peer only" | "Avoid" | "Unclear";

/** One of a Derana channel's three most similar peer channels, by letter only; `matched` at similarity 0.5 or more. */
export interface PeerCandidate {
  rank: number;
  peer: string;
  similarity: number;
  matched: boolean;
}

/** An exploratory note on one suggestion (not pre-registered). */
export interface PeerNote {
  kind: "content_type" | "near_typical";
  pre_registered: false;
  text: string;
}

/** A practice value that is "Works for both" outside the channel's typical bin. Effects: mean change in predicted chance. */
export interface PeerSuggestion {
  rank: number;
  practice: string;
  label: string;
  value: number;
  typical: number;
  value_text: string;
  typical_text: string;
  text: string;
  derana_effect: number;
  peer_effect: number;
  verdict: "Works for both";
  note: PeerNote | null;
}

export interface PeerEffect {
  practice: string;
  label: string;
  value: number;
  value_text: string;
  typical_bin: boolean;
  derana_effect: number;
  peer_effect: number;
  verdict: PeerVerdict;
}

/** One Derana channel, by name. `classes` is null and the lists are empty unless the peer model check passed. */
export interface PeerChannel {
  channel_name: string;
  status: "compared" | "no_similar_peer" | "weak";
  candidates: PeerCandidate[];
  check: { train_videos: number; newest_videos: number; newest_above: number; roc_auc: number | null; weak: boolean; reason: string };
  classes: { works_for_both: number; peer_only: number; avoid: number; unclear: number } | null;
  suggestions: PeerSuggestion[];
  effects: PeerEffect[];
  /** The comparison's quintile bin edges of the text practices (a value is in bin b when b edges are at or below it).
   * Empty unless compared; missing in a file exported before the field. */
  quintile_edges?: Partial<Record<"title_chars" | "description_chars" | "description_lines" | "tag_count", number[]>>;
}

/** The peer comparison: correlational, not causal. Peer channels are named Peer channel A, B, ... only. */
export interface PeersResponse {
  plan: string;
  run_git_commit: string;
  freeze_id: string;
  /** Shown in bold on the page. */
  notes: { causal: string; label: string; text: string; peers: string };
  counts: { targets: number; matched: number; compared: number; peers: number; labelled_peer_videos: number; suggestions: number };
  settings: { top_peers: number; min_similarity: number; weak_below: number; min_newest: number; margin: number; max_suggestions: number };
  channels: PeerChannel[];
}

const PEER_NAME = /^Peer channel [A-Z]{1,2}$/;

function isPeers(data: unknown): data is PeersResponse {
  return hasKeys(data, ["notes", "counts", "settings", "channels", "run_git_commit"])
    && hasKeys(data.notes, ["causal", "label", "text", "peers"])
    && ["causal", "label", "text", "peers"].every((k) => typeof (data.notes as Record<string, unknown>)[k] === "string")
    && hasKeys(data.counts, ["targets", "matched", "compared", "peers", "labelled_peer_videos", "suggestions"])
    && hasKeys(data.settings, ["min_similarity", "weak_below", "margin"])
    && isList(data.channels) && data.channels.every((c) => hasKeys(c, ["channel_name", "status", "candidates", "check", "classes", "suggestions", "effects"])
      && typeof c.channel_name === "string"
      && isList(c.candidates) && c.candidates.every((p) => hasKeys(p, ["peer", "similarity", "matched"]) && typeof p.peer === "string" && PEER_NAME.test(p.peer))
      && hasKeys(c.check, ["train_videos", "newest_videos", "newest_above", "roc_auc", "weak", "reason"])
      && isList(c.suggestions) && c.suggestions.length <= 3
      && c.suggestions.every((s) => hasKeys(s, ["text", "derana_effect", "peer_effect", "verdict", "note"]) && typeof s.text === "string")
      && isList(c.effects)
      && (c.quintile_edges === undefined || (hasKeys(c.quintile_edges, [])
        && Object.values(c.quintile_edges).every((e) => isList(e) && e.every((v) => typeof v === "number")))));
}

export function getPeers(signal?: AbortSignal): Promise<PeersResponse> {
  return getJson(`${BASE}/predictions/peers`, {}, isPeers, signal);
}

export function getPredictions(signal?: AbortSignal): Promise<PredictionsResponse> {
  return getJson(`${BASE}/predictions`, {}, isPredictions, signal);
}

export function getPredictedVideos(channelId: string, signal?: AbortSignal) {
  return getJson(`${BASE}/predictions/videos`, { channel_id: channelId }, isVideos, signal);
}

export function getOpportunities(channelId: string, signal?: AbortSignal): Promise<OpportunitiesResponse> {
  return getJson(`${BASE}/predictions/opportunities`, { channel_id: channelId }, isOpportunities, signal);
}

export function getPlan(query: PlanQuery, signal?: AbortSignal): Promise<PlanResponse> {
  return getJson(`${BASE}/predictions/plan`, { ...query }, isPlan, signal);
}
