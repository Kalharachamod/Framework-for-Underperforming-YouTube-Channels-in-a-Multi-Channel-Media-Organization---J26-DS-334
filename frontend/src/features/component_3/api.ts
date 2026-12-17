/** Component 3 endpoints (paths and parameters exactly as in backend/api/component_3/routes.py). */
import { getJson, hasKeys, isList, type Params, type Validator } from "../../services/apiClient";
import type {
  ChannelPerformanceResponse,
  DashboardSummary,
  OverlapResponse,
  TopBridgesResponse,
  TopicsResponse,
  TopVideosResponse,
  ViewsTimelineResponse,
  BridgeExperimentListResponse,
  BridgePairResponse,
  BridgeRankingResponse,
  ChannelDetailResponse,
  ChannelListResponse,
  ChannelPairListResponse,
  EvaluationMetadataResponse,
  EvaluationRowsResponse,
  EvaluationRunListResponse,
  EvaluationTable,
  HealthResponse,
  ResearchStatusResponse,
  GraphSummaryResponse,
  TopicSimilarityResponse,
  BridgePairsResponse,
  ResearchRunsResponse,
  NeuralModelsResponse,
  CompareResponse,
  ChannelIconsResponse,
  TrustResponse,
} from "./types";

const BASE = "/api/v1/component-3";
export const MAX_PAGE = 100;

const shape =
  <T>(keys: string[], lists: string[] = []): Validator<T> =>
  (d: unknown): d is T =>
    hasKeys(d, keys) && lists.every((k) => isList(d[k]));

const enc = encodeURIComponent;

export interface Context {
  snapshotId?: string | null;
  experimentId?: string | null;
}

const ctx = (c: Context = {}): Params => ({ snapshot_id: c.snapshotId, experiment_id: c.experimentId });
const snap = (c: Context = {}): Params => ({ snapshot_id: c.snapshotId });

export const component3Api = {
  health: (signal?: AbortSignal) =>
    getJson<HealthResponse>("/health", {}, shape(["status", "version"]), signal),

  status: (c: Context, signal?: AbortSignal) =>
    getJson<ResearchStatusResponse>(`${BASE}/status`, snap(c), shape(["research_data", "artifacts"], ["artifacts", "snapshots"]), signal),

  channels: (c: Context, signal?: AbortSignal) =>
    getJson<ChannelListResponse>(`${BASE}/channels`, snap(c), shape(["snapshot_id", "items"], ["items"]), signal),

  channel: (channelId: string, c: Context, signal?: AbortSignal) =>
    getJson<ChannelDetailResponse>(`${BASE}/channels/${enc(channelId)}`, snap(c), shape(["channel_id", "snapshot_id"]), signal),

  channelPairs: (channelId: string, c: Context, limit: number, offset: number, signal?: AbortSignal) =>
    getJson<ChannelPairListResponse>(
      `${BASE}/channels/${enc(channelId)}/pairs`,
      { ...snap(c), limit, offset },
      shape(["items", "total"], ["items"]),
      signal,
    ),

  experiments: (c: Context, signal?: AbortSignal) =>
    getJson<BridgeExperimentListResponse>(`${BASE}/bridge/experiments`, snap(c), shape(["snapshot_id", "items"], ["items"]), signal),

  ranking: (source: string, c: Context, limit: number, offset: number, includeUnscored: boolean, signal?: AbortSignal) =>
    getJson<BridgeRankingResponse>(
      `${BASE}/bridge/${enc(source)}/destinations`,
      { ...ctx(c), limit, offset, include_unscored: includeUnscored },
      shape(["items", "total", "experiment_id", "snapshot_id"], ["items"]),
      signal,
    ),

  pair: (source: string, destination: string, c: Context, signal?: AbortSignal) =>
    getJson<BridgePairResponse>(
      `${BASE}/bridge/${enc(source)}/destinations/${enc(destination)}`,
      ctx(c),
      shape(["score_breakdown", "explanation_status", "experiment_id"], ["explanation_reasons", "uncertainty_notes"]),
      signal,
    ),

  evaluationRuns: (c: Context, signal?: AbortSignal) =>
    getJson<EvaluationRunListResponse>(`${BASE}/evaluation/runs`, snap(c), shape(["items"], ["items"]), signal),

  evaluationMetadata: (evaluationId: string, c: Context, signal?: AbortSignal) =>
    getJson<EvaluationMetadataResponse>(
      `${BASE}/evaluation/${enc(evaluationId)}/metadata`,
      snap(c),
      shape(["evaluation_id", "methods"]),
      signal,
    ),

  evaluationRows: (
    evaluationId: string,
    table: EvaluationTable,
    c: Context,
    filters: { method?: string; metric?: string; limit?: number; offset?: number },
    signal?: AbortSignal,
  ) =>
    getJson<EvaluationRowsResponse>(
      `${BASE}/evaluation/${enc(evaluationId)}/${table}`,
      { ...snap(c), method: filters.method, metric: filters.metric, limit: filters.limit ?? MAX_PAGE, offset: filters.offset ?? 0 },
      shape(["items", "total", "columns"], ["items", "columns"]),
      signal,
    ),

  /** Significance, manipulation filter, bot injection and hidden-link results (each part may be missing). */
  trust: (c: Context, signal?: AbortSignal) =>
    getJson<TrustResponse>(`${BASE}/trust`, snap(c),
      shape(["significance", "manipulation_filter", "bot_injection", "link_prediction"]), signal),

  dashboardSummary: (c: Context, signal?: AbortSignal) =>
    getJson<DashboardSummary>(`${BASE}/dashboard/summary`, snap(c), shape(["channels", "videos", "unique_commenters"]), signal),

  dashboardChannels: (c: Context, signal?: AbortSignal) =>
    getJson<ChannelPerformanceResponse>(`${BASE}/dashboard/channels`, snap(c), shape(["items"], ["items"]), signal),

  topVideos: (c: Context, limit: number, signal?: AbortSignal, sort: "views" | "likes" | "comments" = "views") =>
    getJson<TopVideosResponse>(`${BASE}/dashboard/top-videos`, { ...snap(c), limit, sort }, shape(["items"], ["items"]), signal),

  viewsTimeline: (c: Context, granularity: "week" | "month", periods: number, signal?: AbortSignal) =>
    getJson<ViewsTimelineResponse>(`${BASE}/dashboard/views-timeline`, { ...snap(c), granularity, periods },
      shape(["periods", "series"], ["periods", "series"]), signal),

  overlap: (c: Context, signal?: AbortSignal) =>
    getJson<OverlapResponse>(`${BASE}/dashboard/overlap`, snap(c), shape(["nodes", "edges"], ["nodes", "edges"]), signal),

  topics: (c: Context, signal?: AbortSignal) =>
    getJson<TopicsResponse>(`${BASE}/dashboard/topics`, snap(c), shape(["items"], ["items"]), signal),

  topBridges: (c: Context, limit: number, signal?: AbortSignal) =>
    getJson<TopBridgesResponse>(`${BASE}/dashboard/top-bridges`, { ...ctx(c), limit }, shape(["items", "experiment_id"], ["items"]), signal),

  graphSummary: (c: Context, signal?: AbortSignal) =>
    getJson<GraphSummaryResponse>(`${BASE}/graph/summary`, snap(c),
      shape(["node_counts", "degree_distribution", "diffusion"], ["degree_distribution", "representations", "channel_connectivity"]), signal),

  topicSimilarity: (c: Context, signal?: AbortSignal) =>
    getJson<TopicSimilarityResponse>(`${BASE}/topics/similarity`, snap(c), shape(["channels", "cells"], ["channels", "cells"]), signal),

  /** Every stored scored pair of the experiment, ordered by the backend (bounded by the channel pairs). */
  bridgePairs: (c: Context, signal?: AbortSignal) =>
    getJson<BridgePairsResponse>(`${BASE}/bridge/pairs`, ctx(c), shape(["items", "experiment_id"], ["items"]), signal),

  neuralModels: (c: Context, signal?: AbortSignal) =>
    getJson<NeuralModelsResponse>(`${BASE}/models/neural`, snap(c), shape(["hgt", "metapath2vec"]), signal),

  researchRuns: (c: Context, signal?: AbortSignal) =>
    getJson<ResearchRunsResponse>(`${BASE}/experiments/runs`, snap(c), shape(["items", "row_counts"], ["items"]), signal),

  /** Pair-level change between an older snapshot and the selected one (backend checks compatibility). */
  compare: (baseSnapshotId: string, snapshotId: string, signal?: AbortSignal) =>
    getJson<CompareResponse>(`${BASE}/bridge/compare`, { base_snapshot_id: baseSnapshotId, snapshot_id: snapshotId },
      shape(["compatible", "items", "note"], ["items"]), signal),

  /** Public channel profile-image URLs (presentation only). */
  channelIcons: (signal?: AbortSignal) =>
    getJson<ChannelIconsResponse>(`${BASE}/dashboard/channel-icons`, {}, shape(["items"], ["items"]), signal),

  /** All rows of an evaluation table, following pages (bounded to 20 pages). */
  async evaluationAllRows(
    evaluationId: string,
    table: EvaluationTable,
    c: Context,
    filters: { method?: string; metric?: string },
    signal?: AbortSignal,
  ): Promise<EvaluationRowsResponse> {
    const first = await component3Api.evaluationRows(evaluationId, table, c, { ...filters, limit: MAX_PAGE }, signal);
    const items = [...first.items];
    for (let page = 1; items.length < first.total && page < 20; page += 1) {
      const next = await component3Api.evaluationRows(evaluationId, table, c, { ...filters, limit: MAX_PAGE, offset: page * MAX_PAGE }, signal);
      if (next.items.length === 0) break;
      items.push(...next.items);
    }
    return { ...first, items, limit: items.length, offset: 0 };
  },
};
