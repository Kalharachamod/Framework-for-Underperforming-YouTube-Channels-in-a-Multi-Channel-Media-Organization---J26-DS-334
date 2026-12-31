/**
 * Component 1 dashboard pages with a mocked API (synthetic owned channels only; no backend).
 */
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { PeerChannel, PeerSuggestion } from "../src/features/component_1/api";
import { C1Routes } from "../src/features/component_1/C1Routes";
import { binOf, comparePlan, peersAgree, planValue, practiceValueText } from "../src/features/component_1/components/PeerPlan";
import { descriptionFeatures, titleFeatures } from "../src/features/component_1/textStyle";
import { API_BASE_URL } from "../src/services/apiClient";
import textCases from "./c1_text_style_cases.json";
import { mockFetch } from "./fixtures";

const SOURCE = "YouTube Data API v3 · collected nightly";
const AS_OF = "2026-10-21T20:40:00Z";
const SCHEDULE = { local_time: "02:00", timezone: "Asia/Colombo", label: "02:00 Asia/Colombo (planned)", next_run_at: "2026-10-22T20:30:00Z", basis: "planned" };

const channels = {
  configured: true, message: null, as_of: AS_OF, source: SOURCE,
  channels: [
    {
      channel_id: "UC_synthetic_owned_A", channel_name: "Owned Channel A", observed_at: AS_OF,
      subscribers: 1000, total_views: 50000, video_count: 120, views_per_subscriber: 50,
      previous_observed_at: "2026-10-20T20:40:00Z", subscribers_change: 10, views_change: 700, videos_tracked: 4,
      trend: [{ day: "2026-10-21", subscribers: 990, views: 49300 }, { day: "2026-10-22", subscribers: 1000, views: 50000 }],
    },
    {
      channel_id: "UC_synthetic_owned_B", channel_name: "Owned Channel B", observed_at: null,
      subscribers: null, total_views: null, video_count: null, views_per_subscriber: null,
      previous_observed_at: null, subscribers_change: null, views_change: null, videos_tracked: 0, trend: [],
    },
  ],
};

const collection = {
  configured: true, message: null, as_of: AS_OF, source: SOURCE, schedule: SCHEDULE,
  last_run: { collection_date: "2026-10-22", scheduled_for: "2026-10-21T20:30:00Z", started_at: "2026-10-21T20:31:00Z", ended_at: AS_OF, status: "complete" },
  totals: { owned_channels: 2, owned_videos_tracked: 4 },
  days: [
    { collection_date: "2026-10-22", status: "complete", channel_snapshots: 2, video_snapshots: 9 },
    { collection_date: "2026-10-21", status: "partial", channel_snapshots: 1, video_snapshots: 4 },
  ],
};

const notConfigured = { configured: false, message: "Component 1 dashboard data access is not configured on this server.", as_of: null, source: SOURCE };

const reason = (text: string, kind = "choice", push = 0.5) => ({ reason: text, kind, push, text });
const INDICATORS = { views_per_subscriber: 0.00102, views_per_day: 574.25, likes_per_1000_views: 4.94, comments_per_1000_views: null };
const video = (i: number, overrides = {}) => ({
  video_id: `synthetic-${i}`, published_at: "2026-12-01T10:00:00Z", duration_seconds: 1132, probability: 0.62, predicted_above: true, confidence: "Medium", above_baseline: true,
  views_7_days: 2000, usual_views_7_days: 999, indicators: INDICATORS, reasons: [reason("A length of 18 min 52 s raised the estimate.")], ...overrides,
});
const planChannel = (id: string, name: string, overrides = {}) => ({
  channel_id: id, channel_name: name, training_videos: 60, views_to_beat: 999, typical_gap_days: 0.25, typical_length: 125, typical_hour: 18,
  longest_usual_gap_days: 2, usual_length: [30, 600], videos_per_hour: [], categories: [{ category_id: "25", name: "News & Politics", videos: 60 }], ...overrides,
});
const predictions = {
  freeze_id: "synthetic", data_up_to: "2026-12-13",
  summary: {
    strategies: [{ strategy: "similarity_weighted", test: 0.7018, cold_start: 0.5856 }, { strategy: "channel_only", test: 0.6598, cold_start: 0.5 },
      { strategy: "traditional_pooled", test: 0.649517, cold_start: 0.5729 }],
    comparisons: [{ evaluation: "test", against: "traditional_pooled", difference: 0.0523, low: -0.028512, high: 0.1413 },
      { evaluation: "test", against: "channel_only", difference: 0.042, low: -0.030527, high: 0.118572 }],
    test_period: { first_day: "2026-11-30", last_day: "2026-12-05", videos: 27, above_baseline: 9, channels: 2, channels_in_metric: 1 },
  },
  classification: { threshold: 0.4321, accuracy: 0.6719, balanced_accuracy: 0.639, precision: 0.5845, recall: 0.4979, f1: 0.5378, majority_accuracy: 0.6167 },
  confidence_check: [{ level: "High", videos: 390, correct: 271 }, { level: "Medium", videos: 80, correct: 53 }, { level: "Low", videos: 171, correct: 113 }],
  indicators: [{ channel_id: "UC_synthetic_owned_A", channel_name: "Owned Channel A", videos: 3968, ...INDICATORS },
    { channel_id: "UC_synthetic_owned_B", channel_name: "Owned Channel B", videos: 12, ...INDICATORS, views_per_day: 11.99, comments_per_1000_views: 0.8124 }],
  importance: [{ reason: "length", label: "Video length", value: 0.6213 }, { reason: "category", label: "Category", value: 0.009 }],
  track_record: [{ low: 0.4, high: 0.6, videos: 104, above_baseline: 40 }, { low: 0.6, high: 0.8, videos: 66, above_baseline: 36 }],
  channels: [{ channel_id: "UC_synthetic_owned_A", channel_name: "Owned Channel A", test_videos: 25, above_baseline: 8, roc_auc: 0.7707 },
    { channel_id: "UC_synthetic_owned_B", channel_name: "Owned Channel B", test_videos: 2, above_baseline: 1, roc_auc: null }],
  plan: {
    available: true, message: null,
    channels: [planChannel("UC_synthetic_owned_A", "Owned Channel A"),
      planChannel("UC_synthetic_owned_C", "Owned Channel C", { typical_length: 45, typical_gap_days: 1, categories: [{ category_id: "24", name: "Entertainment", videos: 60 }] })],
    not_enough_history: [{ channel_id: "UC_synthetic_owned_B", channel_name: "Owned Channel B", training_videos: 3 }],
  },
};
const improvement = (status: string, overrides = {}) => ({
  status, message: {
    suggestions: "Changes inside this channel's usual range that bring the estimate to its usual level: fewest changes first, then the largest gain.",
    already_above: "This plan is already above the channel's usual level.",
    not_enough_history: "Not enough history to suggest changes.",
    none_reach: "No change inside this channel's usual range brings the estimate to its usual level.",
    outside_suggestions: "The estimate is above the usual level, but this plan is outside the channel's usual range, so the estimate is less reliable. Plans inside the usual range that also reach the usual level:",
    outside_none_reach: "The estimate is above the usual level, but this plan is outside the channel's usual range, so the estimate is less reliable. No plan inside the usual range reaches the usual level.",
  }[status], threshold: 0.432139, best_probability: null, suggestions: [], ...overrides,
});
// Above the usual level but outside the usual range (an hour without past videos): Low confidence.
const planned = {
  channel_id: "UC_synthetic_owned_A", probability: 0.7234, predicted_above: true, confidence: "Low", views_to_beat: 999, days_since_previous_upload: 0.25,
  reasons: [reason("A length of 2 min 5 s raised the estimate."), reason("The channel's size (small) lowered the estimate.", "history", -0.2)],
  track_record: { low: 0.6, high: 0.8, videos: 66, above_baseline: 36 }, warnings: ["This channel has no past videos published at this hour."],
  improvement: improvement("outside_none_reach", { best_probability: 0.4012 }),
};
const plannedInside = { ...planned, confidence: "Medium", warnings: [], improvement: improvement("already_above") };
const suggestion = (changes: [string, string, string, string][], probability: number, overrides = {}) => ({
  changes: changes.map(([feature, label, old, now]) => ({ feature, label, old, new: now })), probability, gain: probability - 0.2512,
  confidence: "Medium", duration_seconds: 1350, publish_hour: 20, publish_weekday: 0, days_since_previous_upload: 0.25, ...overrides,
});
const plannedBelow = {
  ...planned, probability: 0.2512, predicted_above: false, confidence: "Medium", warnings: [],
  improvement: improvement("suggestions", { best_probability: 0.8123, suggestions: [
    suggestion([["length", "Length", "2 min 5 s", "22 min 30 s"]], 0.8123),
    suggestion([["hour", "Publish hour", "18:00–18:59", "20:00–20:59"]], 0.4511, { duration_seconds: 125 }),
    suggestion([["length", "Length", "2 min 5 s", "5 min 0 s"], ["gap", "Time since previous upload", "6.0 hours", "1.0 days"]], 0.6),
  ] }),
};

// Run 5 answer for a plan with text: reasons in counts only (the API never repeats the text); one field was blank.
const plannedRun5 = {
  channel_id: "UC_synthetic_owned_A", probability: 0.5812, predicted_above: true, threshold: 0.3721740543842315, days_since_previous_upload: 0.25,
  reasons: [
    { reason: "title", label: "Title style", push: 0.31, typical: false, text: "Title style (a title of 44 characters) raised the run 5 estimate." },
    { reason: "description", label: "Description style", push: -0.12, typical: true, text: "Description style (this channel's typical value) lowered the run 5 estimate." },
    { reason: "tags", label: "Number of tags", push: 0.05, typical: false, text: "Number of tags (4) raised the run 5 estimate." },
  ],
  track_record: { low: 0.4, high: 0.6, videos: 120, above_baseline: 50 },
  track_record_note: "Synthetic note: run 5 test predictions on the reused test week, not a fresh test.",
};
const PLAN_TITLE = "Synthetic plan title, invented for the test";
const PLAN_DESCRIPTION = "Invented first line of a description";

const slot = (hour: number, overrides = {}) => ({
  duration_seconds: 1350, publish_weekday: 0, publish_hour: hour, category_id: "25", category: "News & Politics", probability: 0.768,
  confidence: "High", warnings: [], reasons: [reason("A length of 22 min 30 s raised the estimate.")], ...overrides,
});
const best = {
  channel_id: "UC_synthetic_owned_A", channel_name: "Owned Channel A", plans_scored: 840, days_since_previous_upload: 0.25,
  inside: [slot(19), slot(20)],
  outside: [slot(3, { probability: 0.886, confidence: "Low", warnings: ["This channel has no past videos published at this hour."] })],
};

const unseen = (channel: number, overrides = {}) => ({
  channel, videos: 40, above_baseline: 20, counted: true, roc_auc: 0.6, roc_auc_traditional_pooled: 0.55, pr_auc: 0.62,
  neighbour: "Owned Channel A", similarity: 0.82, ...overrides,
});
const holdout = {
  export_id: "synthetic_export", training_freeze: "freeze_synthetic", run_git_commit: "1aab2b7ad73d314e0c096cfdf42489fc4314fd80",
  pre_registered: "docs/component_1_refinement_plan.md", period: { first_day: "2026-11-30", last_day: "2026-12-05" },
  profile_before: "2026-11-22", channels_in_export: 15, channels_scored: 12, channels_in_metric: 8, videos: 560, above_baseline: 269,
  threshold: 0.432139, resamples: 5000, seed: 42,
  primary: { strategy: "similarity_weighted", estimate: 0.555454, low: 0.480357, high: 0.61889 },
  derana_test: { estimate: 0.702, channels: 6 },
  difference: { against: "traditional_pooled", estimate: 0.002703, low: -0.071535, high: 0.079396 },
  rules: [
    { rule: "generalizes", label: "The similarity-weighted model generalizes", criterion: "The lower end of its 95% interval is above 0.5", met: false },
    { rule: "similarity_helps", label: "Similarity helps on unseen channels", criterion: "The 95% interval of similarity-weighted minus traditional pooling is entirely above 0", met: false },
  ],
  strategies: [
    { strategy: "similarity_weighted", mean_channel_roc_auc: 0.555454, roc_auc: 0.640574, pr_auc: 0.655211 },
    { strategy: "traditional_pooled", mean_channel_roc_auc: 0.552751, roc_auc: 0.628521, pr_auc: 0.646878 },
    { strategy: "channel_only", mean_channel_roc_auc: 0.5, roc_auc: 0.5, pr_auc: 0.480357 },
  ],
  classification: [
    { model: "similarity_weighted", predicted_positive_rate: 0.398214, accuracy: 0.589286, balanced_accuracy: 0.585419, precision: 0.587444, recall: 0.486989, f1: 0.53252 },
    { model: "majority_class", predicted_positive_rate: 0, accuracy: 0.519643, balanced_accuracy: 0.5, precision: null, recall: 0, f1: 0 },
  ],
  f1_all_positive: 0.648975,
  channels: [
    unseen(1, { videos: 1, above_baseline: 1, counted: false, roc_auc: null, roc_auc_traditional_pooled: null, pr_auc: 1, neighbour: "Owned Channel B" }),
    unseen(2),
    unseen(3, { videos: 12, roc_auc: 0, roc_auc_traditional_pooled: 0.25 }),
  ],
};
const HOLDOUT_SEEN = "Synthetic warning: these holdout videos were seen before.";
const HOLDOUT_TEXT = "Synthetic warning: the text is as it was on the upload day.";
const holdoutRun5 = {
  pre_registered: "docs/component_1_run5_plan.md", section: "Holdout run 5 (secondary)", run_git_commit: "9".repeat(40),
  warnings: { holdout_seen_before: HOLDOUT_SEEN, upload_day_text: HOLDOUT_TEXT },
  videos: 560, channels_in_metric: 8, resamples: 5000, seed: 42, same_neighbours: true,
  rules: [
    { rule: "generalizes_run5", label: "B generalizes (run 5)", criterion: "The lower end of B's 95% interval is above 0.5", met: true,
      estimate: 0.606139, low: 0.523396, high: 0.679734 },
    { rule: "similarity_helps_run5", label: "Similarity helps on the holdout (run 5)", criterion: "The 95% interval of B minus A is entirely above 0",
      met: false, estimate: 0.054397, low: -0.020867, high: 0.130755 },
    { rule: "text_helps", label: "Text-style features help on the holdout",
      criterion: "The 95% interval of B (run 5) minus B (run 4), on the same videos, is entirely above 0", met: false,
      estimate: 0.050686, low: -0.042955, high: 0.144844 },
  ],
  overall: { run5: { mean_channel_roc_auc: 0.606139, roc_auc: 0.579274 }, run4: { mean_channel_roc_auc: 0.555454, roc_auc: 0.640574 } },
  classes: { threshold: 0.372174, predicted_positive_rate: 0.751786, accuracy: 0.5, majority_accuracy: 0.519643 },
  channels: [
    { channel: 1, videos: 1, counted: false, roc_auc: null, roc_auc_run4: null, roc_auc_traditional_pooled: null },
    { channel: 2, videos: 40, counted: true, roc_auc: 0.65, roc_auc_run4: 0.6, roc_auc_traditional_pooled: 0.58 },
    { channel: 3, videos: 12, counted: true, roc_auc: 0.5, roc_auc_run4: 0, roc_auc_traditional_pooled: 0.4 },
  ],
  small_channel: { channel: 3, videos: 12, run5: 0.5, run4: 0, contribution: 0.0625, gain: 0.050686,
    others: { channels: 7, run5: 0.621302, run4: 0.634804 }, pre_registered: false },
};

const run5Metrics = (mean: number) => ({ mean_channel_roc_auc: mean, roc_auc: mean + 0.01, pr_auc: 0.6 });
const run5 = {
  freeze_id: "synthetic", run_git_commit: "5".repeat(40), plan: "docs/component_1_run5_plan.md", train_videos: 3441, test_videos: 634,
  text_features: 20,
  warnings: { test_week_reused: "Synthetic warning: the test week is reused.", upload_day_text: "Synthetic warning: upload-day text is assumed." },
  primary: { strategy: "similarity_weighted", run5: 0.782, run4: 0.702, difference: 0.081, low: 0.007, high: 0.159, channels: 6,
    videos: 634, resamples: 5000, seed: 42, met: true },
  strategies: [
    { strategy: "similarity_weighted", run5: run5Metrics(0.782), run4: run5Metrics(0.702) },
    { strategy: "channel_only", run5: run5Metrics(0.668), run4: run5Metrics(0.66) },
    { strategy: "traditional_pooled", run5: run5Metrics(0.757), run4: run5Metrics(0.65) },
  ],
  comparisons: [{ against: "traditional_pooled", difference: 0.025, low: -0.069, high: 0.106 },
    { against: "channel_only", difference: 0.114, low: 0.032, high: 0.2 }],
  shap: { text_share: 0.462, top: [{ feature: "baseline_7", label: "Channel's usual views (7 days)", text: false, value: 0.61 },
    { feature: "title_chars", label: "Title length (characters)", text: true, value: 0.32 }] },
};

const PEER_NOTES = {
  causal: "Synthetic note: correlational, not causal.",
  label: "Synthetic note: the peer label is not the Derana label.",
  text: "Synthetic note: only the form of the text is used.",
  peers: "Synthetic note: peer channels are named by letter.",
};
const peerSuggestion = (rank: number, overrides = {}) => ({
  rank, practice: "title_emoji_count", label: "Emoji in the title", value: 1, typical: 0, value_text: "1", typical_text: "0",
  text: "Add one emoji to the title", derana_effect: 0.144, peer_effect: 0.286, verdict: "Works for both", note: null, ...overrides,
});
const LENGTH_NOTE = "Exploratory, not pre-registered: about 34 min 52 s against a typical 1 min 56 s. Synthetic proxy note.";
const NEAR_NOTE = "Exploratory, not pre-registered: 1,925 is practically the typical value (1,919). Synthetic bin note.";
const peerEffect = (value: number, verdict: string, typical = false) => ({
  practice: "hour", label: "Publish hour", value, value_text: `${String(value).padStart(2, "0")}:00–${String(value).padStart(2, "0")}:59`,
  typical_bin: typical, derana_effect: verdict === "Avoid" ? -0.03 : 0.084, peer_effect: verdict === "Avoid" ? -0.05 : 0.094, verdict,
});
const peerChannelCompared = {
  channel_name: "Owned Channel A", status: "compared",
  candidates: [{ rank: 1, peer: "Peer channel E", similarity: 0.953817, matched: true },
    { rank: 2, peer: "Peer channel G", similarity: 0.952515, matched: true },
    { rank: 3, peer: "Peer channel I", similarity: 0.495747, matched: false }],
  check: { train_videos: 12625, newest_videos: 2949, newest_above: 1473, roc_auc: 0.744258, weak: false, reason: "" },
  classes: { works_for_both: 17, peer_only: 16, avoid: 19, unclear: 70 },
  suggestions: [
    peerSuggestion(1, { practice: "length", label: "Video length", value: 2092, typical: 116.5, value_text: "34 min 52 s", typical_text: "1 min 56 s",
      text: "Make the video about 34 min 52 s long instead of about 1 min 56 s", derana_effect: 0.293, peer_effect: 0.288,
      note: { kind: "content_type", pre_registered: false, text: LENGTH_NOTE } }),
    peerSuggestion(2),
    peerSuggestion(3, { practice: "hour", label: "Publish hour", value: 19, typical: 17, value_text: "19:00–19:59", typical_text: "17:00–17:59",
      text: "Publish at 19:00–19:59 instead of 17:00–17:59", derana_effect: 0.084, peer_effect: 0.094 }),
  ],
  effects: [peerEffect(17, "Unclear", true), peerEffect(19, "Works for both"), peerEffect(3, "Avoid")],
};
const peerChannelNear = {
  ...peerChannelCompared, channel_name: "Owned Channel D",
  candidates: [{ rank: 1, peer: "Peer channel M", similarity: 0.852433, matched: true }],
  classes: { works_for_both: 3, peer_only: 2, avoid: 1, unclear: 9 },
  suggestions: [peerSuggestion(1, { practice: "description_chars", label: "Description length (characters)", value: 1925, typical: 1919,
    value_text: "1,925", typical_text: "1,919", text: "Use a description of about 1,925 characters instead of about 1,919",
    derana_effect: 0.077, peer_effect: 0.135, note: { kind: "near_typical", pre_registered: false, text: NEAR_NOTE } })],
};
const peerChannelAlone = {
  channel_name: "Owned Channel B | English", status: "no_similar_peer",
  candidates: [{ rank: 1, peer: "Peer channel L", similarity: 0.408272, matched: false },
    { rank: 2, peer: "Peer channel J", similarity: 0.069116, matched: false }],
  check: { train_videos: 0, newest_videos: 0, newest_above: 0, roc_auc: null, weak: true, reason: "no similar peer" },
  classes: null, suggestions: [], effects: [],
};
const peerChannelWeak = {
  ...peerChannelAlone, channel_name: "Owned Channel C", status: "weak",
  candidates: [{ rank: 1, peer: "Peer channel B", similarity: 0.55, matched: true }],
  check: { train_videos: 200, newest_videos: 30, newest_above: 15, roc_auc: 0.52, weak: true, reason: "ROC-AUC below 0.55" },
};
const peers = {
  plan: "docs/component_1_peer_plan.md", run_git_commit: "e0a4e85" + "0".repeat(33), freeze_id: "synthetic",
  notes: PEER_NOTES,
  counts: { targets: 4, matched: 3, compared: 2, peers: 15, labelled_peer_videos: 31443, suggestions: 4 },
  settings: { top_peers: 3, min_similarity: 0.5, weak_below: 0.55, min_newest: 20, margin: 0.02, max_suggestions: 3 },
  channels: [peerChannelAlone, peerChannelCompared, peerChannelWeak, peerChannelNear],
};

type Routes1 = Partial<Record<"collection" | "channels" | "predictions" | "predictions/videos" | "predictions/opportunities" | "predictions/plan" | "predictions/plan/run5" | "predictions/run5" | "predictions/peers" | "holdout", { status?: number; body: unknown }>>;

function api(routes: Routes1) {
  return mockFetch((url) => {
    const key = url.pathname.replace("/api/v1/component-1/", "") as keyof Routes1;
    return routes[key];
  });
}

function Where() {
  return <output data-testid="where">{useLocation().pathname}</output>;
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/c1/*" element={<C1Routes />} />
      </Routes>
      <Where />
    </MemoryRouter>,
  );
}

describe("Component 1 Channel Portfolio", () => {
  it("shows owned channels from the API with as-of label, change and trend", async () => {
    const fetchMock = api({ channels: { body: channels } });
    renderAt("/c1/portfolio");
    const table = await screen.findByRole("table");
    const rowA = within(table).getByRole("row", { name: /Owned Channel A/ });
    expect(within(rowA).getByText("1,000")).toBeInTheDocument();
    expect(within(rowA).getByText("50,000")).toBeInTheDocument();
    expect(within(rowA).getByText("50.00")).toBeInTheDocument();
    expect(rowA).toHaveTextContent("+700");
    expect(rowA).toHaveTextContent("+10");
    expect(within(rowA).getByRole("img", { name: /Owned Channel A: total views per day/ })).toBeInTheDocument();
    const rowB = within(table).getByRole("row", { name: /Owned Channel B/ });
    expect(rowB).toHaveTextContent("Needs two days");
    expect(within(rowB).getAllByText("—").length).toBeGreaterThan(3);
    expect(screen.getAllByText(/As of 22 Oct 2026, 02:10 Asia\/Colombo · YouTube Data API v3 · collected nightly/).length).toBeGreaterThan(0);
    const urls = fetchMock.mock.calls.map((c) => String(c[0]));
    expect(urls).toEqual([`${API_BASE_URL}/api/v1/component-1/channels`]);
    expect(urls.some((u) => u.includes("127.0.0.1"))).toBe(false);
  });

  it("explains a connected database without snapshots", async () => {
    api({ channels: { body: { ...channels, as_of: null, channels: [{ ...channels.channels[1] }] } } });
    renderAt("/c1/portfolio");
    expect(await screen.findByText("No channel snapshots yet")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});

describe("Component 1 Data Collection", () => {
  it("shows last run, planned next run, owned totals and per-day snapshots", async () => {
    api({ collection: { body: collection } });
    renderAt("/c1/collection");
    expect(await screen.findByText("02:00 Asia/Colombo (planned)")).toBeInTheDocument();
    expect(screen.getByText("Derana channels tracked").parentElement).toHaveTextContent("2");
    expect(screen.getByText("Derana videos tracked").parentElement).toHaveTextContent("4");
    expect(screen.getByText("Last nightly run").parentElement).toHaveTextContent("complete");
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent("2026-10-22");
    expect(rows[2]).toHaveTextContent("partial");
    expect(screen.getAllByText(/YouTube Data API v3 · collected nightly/).length).toBeGreaterThan(1);
  });
});

describe("Component 1 states", () => {
  it("shows a polite panel and no numbers when data access is not configured", async () => {
    api({ collection: { body: { ...notConfigured, schedule: SCHEDULE, last_run: null, totals: null, days: [] } } });
    renderAt("/c1/collection");
    expect(await screen.findByText("Component 1 data is not connected yet")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByText("Derana channels tracked")).not.toBeInTheDocument();
  });

  it("shows an error without fallback data when the API fails", async () => {
    api({ channels: { status: 503, body: { error: { code: "storage_unavailable", message: "Component 1 data is temporarily unavailable. Try again later." } } } });
    renderAt("/c1/portfolio");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Component 1 channel portfolio could not be loaded");
    expect(alert).toHaveTextContent("temporarily unavailable");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});

describe("Component 1 Model & Methodology", () => {
  it("describes the method and the project timeline, and shows no results", async () => {
    const fetchMock = api({});
    renderAt("/c1/methodology");
    expect(await screen.findByText("Results available")).toBeInTheDocument();
    expect(screen.getByText(/^Models are trained and the final test is done\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Predictions" })).toHaveAttribute("href", "/c1/predictions");
    expect(screen.getByText(/^How Component 1 predicts channel-specific growth opportunities/)).toBeInTheDocument();
    expect(screen.queryByText(/no model has been trained/i)).not.toBeInTheDocument();
    for (const step of ["Similarity-weighted pooled learning", "Tree-based baselines", "Time-based and holdout evaluation"]) {
      expect(screen.getByRole("heading", { name: step })).toBeInTheDocument();
    }
    const timeline = screen.getByRole("list", { name: "Project timeline" });
    const items = within(timeline).getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual([
      "21 Oct 2026Nightly data collection started (54 nights, none missed)done",
      "6 Dec 2026Data loader, freeze code, channel-relative labels and featuresdone",
      "14 Dec 2026Data freeze (cutoff 13 Dec 23:59)done",
      "14 Dec 20263 strategies x 4 models, tuned on validation; final test run oncedone",
      "14 Dec 2026Cold-start test, SHAP explanations, manipulation resilience testdone",
      "14–15 Dec 2026Predictions page on the dashboarddone",
      "15 Dec 2026Top opportunities, confidence levels, predicted class, normalized indicatorsdone",
      "15–19 Dec 2026Research paperin progress",
      "28 Dec 2026Holdout test on unseen channelsdone",
      "29 Dec 2026Added experiment: text-style features of the title, description and tags (run 5)done",
      "29 Dec 2026Holdout test repeated with the run 5 models (a second look)done",
      "31 Dec 2026Peer comparison with similar public channels (correlational, pre-registered)done",
      "Jan 2027Final report and presentationplanned",
    ]);
    expect(within(timeline).getAllByText("done")).toHaveLength(11);
    expect(within(timeline).getAllByText("in progress")).toHaveLength(1);
    expect(within(timeline).getAllByText("planned")).toHaveLength(1);
    expect(within(timeline).queryByText(/catalogue/i)).not.toBeInTheDocument();
    expect(within(timeline).getAllByRole("link")).toHaveLength(4);
    expect(within(timeline).getByRole("link", { name: /^Peer comparison with similar public channels/ })).toHaveAttribute("href", "/c1/peers");
    expect(within(timeline).getByRole("link", { name: "Holdout test on unseen channels" })).toHaveAttribute("href", "/c1/holdout");
    expect(within(timeline).getByRole("link", { name: /^Added experiment: text-style features/ })).toHaveAttribute("href", "/c1/predictions");
    expect(within(timeline).getByRole("link", { name: "Holdout test repeated with the run 5 models (a second look)" }))
      .toHaveAttribute("href", "/c1/holdout");
    const textStep = screen.getByRole("heading", { name: "Text-style features (added experiment)" }).parentElement;
    expect(textStep).toHaveTextContent("beside the main results and never in their place");
    expect(textStep).toHaveTextContent("the test week was reused, so it is not a fresh test");
    expect(textStep).toHaveTextContent("assumed to be the text of the upload day");
    expect(textStep).toHaveTextContent("never their words or topics");
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/%/);
    expect(text).not.toMatch(/\d\.\d/);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("Component 1 Predictions", () => {
  const A_VIDEOS = Array.from({ length: 25 }, (_, i) => video(i, i === 0 ? { above_baseline: false, views_7_days: 500 } : {}));

  function predictionsApi(overrides: Routes1 = {}) {
    const all: Routes1 = { predictions: { body: predictions }, "predictions/plan": { body: planned },
      "predictions/opportunities": { body: best }, ...overrides };
    return mockFetch((url) => {
      const key = url.pathname.replace("/api/v1/component-1/", "") as keyof Routes1;
      if (key === "predictions/videos" && !all[key]) {
        const id = url.searchParams.get("channel_id");
        return { body: { channel_id: id, videos: id === "UC_synthetic_owned_A" ? A_VIDEOS : [video(90), video(91)] } };
      }
      return all[key];
    });
  }
  const asked = (fetchMock: ReturnType<typeof predictionsApi>, path: string) =>
    fetchMock.mock.calls.map((c) => new URL(String(c[0]))).filter((u) => u.pathname.endsWith(path));

  it("shows the summary and says that the differences are not significant", async () => {
    predictionsApi();
    renderAt("/c1/predictions");
    const cards = await screen.findByRole("region", { name: "Final test results" });
    for (const value of ["0.702", "0.660", "0.650", "0.586", "27"]) expect(within(cards).getByText(value)).toBeInTheDocument();
    expect(cards).toHaveTextContent("Channel-only 0.500, traditional pooling 0.573");
    expect(cards).toHaveTextContent("30 Nov 2026 to 5 Dec 2026");
    expect(screen.getByText("The differences are not statistically significant.")).toBeInTheDocument();
    expect(screen.getByText(/Against the channel-only model: \+0\.042 \(95% interval −0\.031 to \+0\.119\)/)).toBeInTheDocument();
    expect(screen.getByText(/also seen once in an early exploratory run/)).toBeInTheDocument();
    expect(screen.getByText(/Data up to 13 Dec 2026/)).toBeInTheDocument();
    expect(screen.getByRole("figure", { name: /Video length: 0\.62; Category: 0\.01/ })).toBeInTheDocument();
    const trust = screen.getByRole("region", { name: "Predicted chance against the actual results" });
    expect(trust).toHaveTextContent("36 (55%)");
  });

  it("shows run 5 beside run 4 with both warnings, and leaves the run 4 cards unchanged", async () => {
    const fetchMock = predictionsApi({ "predictions/run5": { body: run5 } });
    renderAt("/c1/predictions");
    const card = await screen.findByRole("region", { name: "Added experiment: text-style features (run 5)" });
    const warnings = within(card).getByRole("complementary", { name: "Run 5 warnings" });
    expect(warnings).toHaveTextContent(run5.warnings.test_week_reused);
    expect(warnings).toHaveTextContent(run5.warnings.upload_day_text);
    expect(within(warnings).getAllByText(/^Synthetic warning/).every((p) => p.tagName === "STRONG")).toBe(true);
    expect(card).toHaveTextContent("Added experiment, beside the main results, not instead");
    expect(card).toHaveTextContent('Everything else on this page, the top opportunities and "Plan a video" use run 4 '
      + "(Plan a video adds a run 5 line when a title, description or number of tags is filled).");
    const stats = within(card).getByRole("region", { name: "Run 5 against run 4" });
    expect(within(stats).getByText("Run 5, similarity-weighted").parentElement).toHaveTextContent("0.782");
    expect(within(stats).getByText("Run 4, similarity-weighted (main result)").parentElement).toHaveTextContent("0.702");
    expect(within(stats).getByText("Run 5 minus run 4").parentElement).toHaveTextContent("+0.081");
    expect(stats).toHaveTextContent("95% interval +0.007 to +0.159; paired, 5,000 resamples, seed 42");
    const rule = within(card).getByText("Text-style features help (pre-registered rule)").closest("li")!;
    expect(within(rule).getByText("Met")).toBeInTheDocument();
    expect(rule).toHaveTextContent("on the reused test week, so this is not a fresh test");
    const beside = within(card).getByRole("region", { name: "Run 5 beside run 4 on the test week" });
    expect(within(beside).getByRole("row", { name: /Traditional pooling/ })).toHaveTextContent("0.7570.6500.7670.6600.6000.600");
    expect(within(beside).getAllByRole("row")).toHaveLength(4);
    expect(card).toHaveTextContent("Run 5 similarity-weighted minus traditional pooling: +0.025 (95% interval −0.069 to +0.106).");
    expect(card).toHaveTextContent("Described, not tested");
    expect(card).toHaveTextContent("tested on the same 634 as run 4");
    expect(card).toHaveTextContent("The 20 text columns get 46% of the average size");
    const top = within(card).getByRole("region", { name: "Largest pushes of the run 5 model" });
    expect(within(top).getByRole("row", { name: /Title length/ })).toHaveTextContent("Text style");
    expect(within(top).getByRole("row", { name: /usual views/ })).toHaveTextContent("Run 4 input");
    expect(card).toHaveTextContent("This describes the model, not what causes views.");
    const cards = screen.getByRole("region", { name: "Final test results" });  // run 4, as before
    for (const value of ["0.702", "0.660", "0.650", "0.586", "27"]) expect(within(cards).getByText(value)).toBeInTheDocument();
    expect(cards).not.toHaveTextContent("0.782");
    expect(asked(fetchMock, "/predictions/run5")).toHaveLength(1);
  });

  it("says so when the run 5 rule is not met", async () => {
    predictionsApi({ "predictions/run5": { body: { ...run5, primary: { ...run5.primary, difference: 0.02, low: -0.03, met: false } } } });
    renderAt("/c1/predictions");
    const card = await screen.findByRole("region", { name: "Added experiment: text-style features (run 5)" });
    const rule = within(card).getByText("Text-style features help (pre-registered rule)").closest("li")!;
    expect(within(rule).getByText("Not met")).toBeInTheDocument();
    expect(rule).toHaveTextContent("includes 0");
    expect(within(card).getByRole("complementary", { name: "Run 5 warnings" })).toBeInTheDocument();
  });

  it("hides the run 5 card when run 5 is not exported", async () => {
    const fetchMock = predictionsApi();
    renderAt("/c1/predictions");
    await screen.findByRole("region", { name: "Final test results" });
    await waitFor(() => expect(asked(fetchMock, "/predictions/run5")).toHaveLength(1));
    expect(screen.queryByRole("region", { name: /run 5/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/text-style/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows a run 5 error inside its card, without numbers", async () => {
    predictionsApi({ "predictions/run5": { status: 503, body: { error: { code: "storage_unavailable", message: "Component 1 data is temporarily unavailable. Try again later." } } } });
    renderAt("/c1/predictions");
    const card = await screen.findByRole("region", { name: "Added experiment: text-style features (run 5)" });
    expect(await within(card).findByRole("alert")).toHaveTextContent("temporarily unavailable");
    expect(card).not.toHaveTextContent("0.782");
  });

  it("does not claim 'not significant' when an interval excludes zero", async () => {
    const [first, second] = predictions.summary.comparisons;
    predictionsApi({ predictions: { body: { ...predictions, summary: { ...predictions.summary, comparisons: [first, { ...second, low: 0.01 }] } } } });
    renderAt("/c1/predictions");
    expect(await screen.findByText("Read the differences with their ranges.")).toBeInTheDocument();
    expect(screen.queryByText(/not statistically significant/)).not.toBeInTheDocument();
  });

  it("lists a channel's test videos with result and reasons, page by page, and switches channel", async () => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi();
    renderAt("/c1/predictions");
    const table = within(await screen.findByRole("region", { name: "Test videos of Owned Channel A" }));
    expect(table.getAllByRole("row")).toHaveLength(21);
    const first = table.getAllByRole("row")[1];
    expect(first).toHaveTextContent("18 min 52 s62%");
    expect(first).toHaveTextContent(/62%.*Above.*Medium.*Not above500usual: 999/);
    expect(first).toHaveTextContent("A length of 18 min 52 s raised the estimate.");
    expect(within(first).getByRole("link")).toHaveAttribute("href", "https://www.youtube.com/watch?v=synthetic-0");
    expect(table.getAllByText("Above baseline")).toHaveLength(19);
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(table.getAllByRole("row")).toHaveLength(6);

    await user.selectOptions(screen.getByLabelText("Show per video"), "Normalized indicators");
    expect(table.getByRole("columnheader", { name: "Views per subscriber" })).toBeInTheDocument();
    expect(table.queryByRole("columnheader", { name: "Top 3 reasons" })).not.toBeInTheDocument();
    expect(table.getAllByRole("row")[1]).toHaveTextContent("0.00105744.9—"); // hidden comments are a dash, not 0
    expect(screen.getAllByText(/known only after publishing, 7 days later, and the model\s+does not use them/)).toHaveLength(2);

    await user.selectOptions(screen.getByLabelText("Channel with test videos"), "UC_synthetic_owned_B");
    const other = within(await screen.findByRole("region", { name: "Test videos of Owned Channel B" }));
    expect(other.getAllByRole("row")).toHaveLength(3);
    expect(screen.getByText("Too few test videos to judge the model on this channel.")).toBeInTheDocument();
    expect(asked(fetchMock, "/videos").map((u) => u.searchParams.get("channel_id"))).toEqual(["UC_synthetic_owned_A", "UC_synthetic_owned_B"]);
  });

  it("explains the class and the confidence with the validation check", async () => {
    predictionsApi();
    renderAt("/c1/predictions");
    const card = await screen.findByRole("region", { name: "How to read the class and the confidence" });
    expect(card).toHaveTextContent("its chance is at least 43.2%");
    expect(card).toHaveTextContent('the class was right for 67.2%; always saying "not above" is right for 61.7%');
    expect(card).toHaveTextContent("not how likely it is to be right. On the validation videos the levels were right almost equally often.");
    const rows = within(within(card).getByRole("table")).getAllByRole("row");
    expect(rows[1]).toHaveTextContent(/High.*At least 100 training videos.*39069%/);
    expect(rows[3]).toHaveTextContent(/Low.*Fewer than 20 training videos, or outside its usual range.*17166%/);
  });

  it("does not call the levels equally right when they are not", async () => {
    const [high, ...rest] = predictions.confidence_check;
    predictionsApi({ predictions: { body: { ...predictions, confidence_check: [{ ...high, correct: 380 }, ...rest] } } });
    renderAt("/c1/predictions");
    expect(await screen.findByRole("region", { name: "How to read the class and the confidence" })).not.toHaveTextContent("almost equally often");
  });

  it("lists the top opportunities inside and outside usual practice, per channel", async () => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi();
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Top opportunities" }));
    const inside = within(await card.findByRole("region", { name: "Opportunities inside usual practice" })).getAllByRole("row");
    expect(inside).toHaveLength(3);
    expect(inside[1]).toHaveTextContent(/22 min 30 sMonday19:00–19:59News & Politics77%.*High/);
    expect(inside[1]).toHaveTextContent("A length of 22 min 30 s raised the estimate.");
    const outside = within(card.getByRole("region", { name: "Opportunities outside usual practice" })).getAllByRole("row");
    expect(outside[1]).toHaveTextContent(/89%.*Low.*This channel has no past videos published at this hour\./);
    expect(card.getByText("Outside usual practice")).toBeInTheDocument();
    expect(card.getByText(/Best of 840 made-up videos/)).toHaveTextContent(/not proof/);

    await user.selectOptions(card.getByLabelText("Channel for opportunities"), "UC_synthetic_owned_C");
    await waitFor(() => expect(asked(fetchMock, "/opportunities").map((u) => u.searchParams.get("channel_id")))
      .toEqual(["UC_synthetic_owned_A", "UC_synthetic_owned_C"]));
  });

  it("says so when a channel has no opportunity inside its usual practice, and shows its errors", async () => {
    predictionsApi({ "predictions/opportunities": { body: { ...best, inside: [] } } });
    const { unmount } = renderAt("/c1/predictions");
    expect(await screen.findByText("No opportunity inside usual practice")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Opportunities outside usual practice" })).toBeInTheDocument();
    unmount();
    predictionsApi({ "predictions/opportunities": { status: 503, body: { error: { code: "storage_unavailable", message: "Broken." } } } });
    renderAt("/c1/predictions");
    expect(await screen.findByText(/Opportunities could not be loaded/)).toBeInTheDocument();
  });

  it("shows the median indicators per channel as descriptive numbers", async () => {
    predictionsApi();
    renderAt("/c1/predictions");
    const card = await screen.findByRole("region", { name: "Normalized indicators per channel" });
    const rows = within(within(card).getByRole("table")).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("Owned Channel A3,9680.00105744.9—");
    expect(rows[2]).toHaveTextContent("Owned Channel B120.001012.04.90.81");
    expect(card).toHaveTextContent("Descriptive only:");
  });

  it("estimates a planned video from the channel's typical values and the user's changes", async () => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi();
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    const gap = card.getByLabelText("Hours since previous upload (optional)");
    expect([card.getByLabelText("Length: minutes"), card.getByLabelText("Length: seconds"), gap].map((i) => (i as HTMLInputElement).value)).toEqual(["2", "5", "6"]);
    expect(within(card.getByLabelText("Category")).getAllByRole("option").map((o) => o.textContent)).toEqual(["News & Politics"]);
    expect(card.getByText(/Category barely affects the result/)).toBeInTheDocument();
    expect(card.getByText(/Owned Channel B \(3\)/)).toBeInTheDocument();
    expect(card.getByText(/does not prove/)).toBeInTheDocument();
    expect(asked(fetchMock, "/plan")).toHaveLength(0);

    await user.click(card.getByRole("button", { name: "Estimate" }));
    expect(await card.findByText("72%")).toBeInTheDocument();
    expect(card.getByText("Predicted above").parentElement).toHaveTextContent(/Predicted above Confidence: .*Low/);
    expect(Object.fromEntries(asked(fetchMock, "/plan")[0].searchParams)).toEqual({
      channel_id: "UC_synthetic_owned_A", duration_seconds: "125", category_id: "25", publish_weekday: "0", publish_hour: "18" });
    expect(card.getByText(/of the 66 test videos with an estimate of 60% to 80%, 36 \(55%\) really were above/)).toBeInTheDocument();
    expect(card.getByText("This channel has no past videos published at this hour.")).toBeInTheDocument();
    expect(card.getByRole("heading", { name: "Your choices" })).toBeInTheDocument();
    expect(card.getByRole("heading", { name: "The channel's history" })).toBeInTheDocument();

    await user.selectOptions(card.getByLabelText("Publish weekday"), "Wednesday");
    expect(card.queryByText("72%")).not.toBeInTheDocument(); // the old estimate no longer fits the form
    await user.clear(gap);
    expect(card.getByRole("button", { name: "Estimate" })).toBeDisabled();
    await user.type(gap, "12");
    await user.click(card.getByRole("button", { name: "Estimate" }));
    await card.findByText("72%");
    const query = asked(fetchMock, "/plan")[1].searchParams;
    expect([query.get("publish_weekday"), query.get("days_since_previous_upload")]).toEqual(["2", "0.5"]);

    await user.selectOptions(card.getByLabelText("Channel"), "UC_synthetic_owned_C");
    expect(card.queryByText("72%")).not.toBeInTheDocument();
    expect((card.getByLabelText("Length: seconds") as HTMLInputElement).value).toBe("45");
  });

  it("suggests up to three changes for a plan below the channel's usual level", async () => {
    const user = userEvent.setup();
    predictionsApi({ "predictions/plan": { body: plannedBelow } });
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    expect(card.queryByRole("region", { name: "How to improve this plan" })).not.toBeInTheDocument();
    await user.click(card.getByRole("button", { name: "Estimate" }));
    const box = within(await card.findByRole("region", { name: "How to improve this plan" }));
    expect(box.getByRole("heading", { name: "How to improve this plan" })).toBeInTheDocument();
    const items = Array.from(box.getAllByRole("list")[0].children) as HTMLElement[]; // the numbered suggestions
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("Length: 2 min 5 s → 22 min 30 s");
    expect(items[0]).toHaveTextContent(/New estimate 81% \(\+56 points\)\. Confidence: .*Medium/);
    expect(items[1]).toHaveTextContent("Publish hour: 18:00–18:59 → 20:00–20:59");
    expect(items[2]).toHaveTextContent(/Length: 2 min 5 s → 5 min 0 s.*Time since previous upload: 6\.0 hours → 1\.0 days/);
    expect(box.getByText(/fewest changes first, then the largest gain/)).toBeInTheDocument();
    expect(box.getByText("These are the model's what-if suggestions, not a guarantee. Probabilities above 60% tend to be optimistic.")).toBeInTheDocument();
  });

  it("offers plans inside the usual range for a plan above the usual level but outside the range", async () => {
    const user = userEvent.setup();
    predictionsApi({ "predictions/plan": { body: { ...planned, improvement: improvement("outside_suggestions", { best_probability: 0.6544, suggestions: [
      { ...suggestion([["hour", "Publish hour", "03:00–03:59", "18:00–18:59"]], 0.6544), gain: 0.6544 - 0.7234 },
      { ...suggestion([["hour", "Publish hour", "03:00–03:59", "19:00–19:59"], ["length", "Length", "2 min 5 s", "22 min 30 s"]], 0.7612), gain: 0.7612 - 0.7234 },
    ] }) } } });
    renderAt("/c1/predictions");
    await user.click(await screen.findByRole("button", { name: "Estimate" }));
    const box = within(await screen.findByRole("region", { name: "How to improve this plan" }));
    expect(box.getByText(/^The estimate is above the usual level, but this plan is outside the channel's usual range, so the estimate is less reliable\. Plans inside the usual range that also reach the usual level:$/)).toBeInTheDocument();
    expect(box.queryByText("This plan is already above the channel's usual level.")).not.toBeInTheDocument();
    const items = Array.from(box.getAllByRole("list")[0].children) as HTMLElement[];
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Publish hour: 03:00–03:59 → 18:00–18:59");
    expect(items[0]).toHaveTextContent(/New estimate 65% \(−7 points\)\. Confidence: .*Medium/); // lower than the plan, but inside the range
    expect(items[1]).toHaveTextContent(/New estimate 76% \(\+4 points\)/);
    expect(box.getByText(/These are the model's what-if suggestions, not a guarantee\./)).toBeInTheDocument();
  });

  it.each([
    ["already_above", plannedInside, "This plan is already above the channel's usual level."],
    ["outside_none_reach", planned,
      "The estimate is above the usual level, but this plan is outside the channel's usual range, so the estimate is less reliable. No plan inside the usual range reaches the usual level. The best reachable estimate is 40%."],
    ["not_enough_history", { ...plannedBelow, improvement: improvement("not_enough_history") }, "Not enough history to suggest changes."],
    ["none_reach", { ...plannedBelow, improvement: improvement("none_reach", { best_probability: 0.3812 }) },
      "No change inside this channel's usual range brings the estimate to its usual level. The best reachable estimate is 38%."],
  ])("explains a plan without suggestions (%s)", async (_status, body, text) => {
    const user = userEvent.setup();
    predictionsApi({ "predictions/plan": { body } });
    renderAt("/c1/predictions");
    await user.click(await screen.findByRole("button", { name: "Estimate" }));
    const box = within(await screen.findByRole("region", { name: "How to improve this plan" }));
    expect(box.getByText(text)).toBeInTheDocument();
    expect(box.queryByRole("listitem")).not.toBeInTheDocument();
    expect(box.getByText(/These are the model's what-if suggestions, not a guarantee\./)).toBeInTheDocument();
  });

  it("refuses a plan answer without the improvement box", async () => {
    const user = userEvent.setup();
    const old: Record<string, unknown> = { ...planned };
    delete old.improvement; // an older backend
    predictionsApi({ "predictions/plan": { body: old } });
    renderAt("/c1/predictions");
    await user.click(await screen.findByRole("button", { name: "Estimate" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "How to improve this plan" })).not.toBeInTheDocument();
  });

  it("keeps the results when the server cannot plan videos", async () => {
    const message = "Plan a video is unavailable: install research/component_1/requirements-modeling.txt on the server.";
    predictionsApi({ predictions: { body: { ...predictions, plan: { ...predictions.plan, available: false, message } } } });
    renderAt("/c1/predictions");
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Estimate" })).not.toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Test videos of Owned Channel A" })).toBeInTheDocument();
  });

  it("shows errors of the page and of the estimate", async () => {
    const user = userEvent.setup();
    const failed = (message: string) => ({ status: 503, body: { error: { code: "storage_unavailable", message } } });
    predictionsApi({ "predictions/plan": failed("The estimate failed.") });
    const { unmount } = renderAt("/c1/predictions");
    await user.click(await screen.findByRole("button", { name: "Estimate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The estimate failed.");
    unmount();
    predictionsApi({ predictions: failed("The Component 1 predictions could not be read on this server.") });
    renderAt("/c1/predictions");
    expect(await screen.findByRole("alert")).toHaveTextContent("Component 1 predictions could not be loaded");
  });

  // Plan a video with text (run 5, an added experiment) -------------------------------------------
  const posts = (fetchMock: ReturnType<typeof predictionsApi>) => fetchMock.mock.calls
    .map((c) => ({ url: new URL(String(c[0])), init: (c as unknown[])[1] as RequestInit | undefined }))
    .filter((c) => c.init?.method === "POST");
  const RUN5_LABEL = "Run 5 (added experiment, text-style features); confidence checked for run 4 only";
  const RUN5_WARNING = "Read with care: run 5 was tested on a reused test week, and on the holdout the text-style features did not meet their rule.";

  async function fillText(user: ReturnType<typeof userEvent.setup>, card: { getByLabelText: (text: string) => HTMLElement }, tags = "4") {
    await user.type(card.getByLabelText("Title"), PLAN_TITLE);
    await user.type(card.getByLabelText("Description"), PLAN_DESCRIPTION);
    if (tags !== "") await user.type(card.getByLabelText("Number of tags"), tags);
  }

  it("puts the optional title, description and number of tags in the form, and asks run 5 only when one is filled", async () => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi({ "predictions/plan/run5": { body: plannedRun5 } });
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    const form = within(card.getByRole("form", { name: "Plan a video" }));
    for (const label of ["Title", "Description", "Number of tags"]) {
      const field = form.getByLabelText(label) as HTMLInputElement;
      expect(field.value).toBe("");
      expect(field).toHaveAccessibleDescription(/Optional\. A blank field uses this channel's typical value\./);
    }
    expect(form.getByLabelText("Title")).toHaveAttribute("maxLength", "100");
    expect(form.getByLabelText("Description").tagName).toBe("TEXTAREA");
    expect(form.getByLabelText("Description")).toHaveAttribute("maxLength", "5000");
    expect(form.getByText("Optional. A blank field uses this channel's typical value.")).toBeInTheDocument();
    expect(form.getAllByRole("button", { name: "Estimate" })).toHaveLength(1);  // the same button for both runs
    expect(screen.queryByRole("region", { name: "Added experiment: text-style features (run 5)" })).not.toBeInTheDocument();

    await user.click(card.getByRole("button", { name: "Estimate" }));  // all three blank: run 4 only
    expect(await card.findByText("72%")).toBeInTheDocument();
    expect(card.getByRole("region", { name: "How to improve this plan" })).toBeInTheDocument();
    expect(posts(fetchMock)).toHaveLength(0);
    expect(card.queryByRole("region", { name: "Run 5 estimate" })).not.toBeInTheDocument();
    expect(card.queryByText(/Run 5/)).not.toBeInTheDocument();

    await user.type(card.getByLabelText("Number of tags"), "2.5");
    expect(card.getByRole("button", { name: "Estimate" })).toBeDisabled();  // a whole number of tags from 0 to 500
    await user.clear(card.getByLabelText("Number of tags"));
    await user.type(card.getByLabelText("Number of tags"), "501");
    expect(card.getByRole("button", { name: "Estimate" })).toBeDisabled();
    await user.clear(card.getByLabelText("Number of tags"));
    await user.type(card.getByLabelText("Title"), "   ");  // white space only counts as blank
    await user.click(card.getByRole("button", { name: "Estimate" }));
    await card.findByText("72%");
    expect(posts(fetchMock)).toHaveLength(0);
  });

  it("sends the text in a POST body and shows run 5 under the run 4 line in the same box", async () => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi({ "predictions/plan/run5": { body: plannedRun5 } });
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    await fillText(user, card);
    await user.click(card.getByRole("button", { name: "Estimate" }));
    const run5 = await card.findByRole("region", { name: "Run 5 estimate" });

    const sent = posts(fetchMock);
    expect(sent).toHaveLength(1);
    expect(sent[0].url.pathname).toBe("/api/v1/component-1/predictions/plan/run5");
    expect(sent[0].url.search).toBe("");
    expect(new Headers(sent[0].init!.headers).get("Content-Type")).toBe("application/json");
    expect(sent[0].init!.cache).toBe("no-store");
    expect(JSON.parse(String(sent[0].init!.body))).toEqual({
      channel_id: "UC_synthetic_owned_A", duration_seconds: 125, category_id: "25", publish_weekday: 0, publish_hour: 18,
      title: PLAN_TITLE, description: PLAN_DESCRIPTION, tag_count: 4 });
    const urls = fetchMock.mock.calls.map((c) => decodeURIComponent(String(c[0])));
    expect(urls.filter((u) => u.includes("Synthetic plan") || u.includes("Invented first") || /[?&](title|description|tag_count)=/.test(u))).toEqual([]);
    expect(Object.fromEntries(asked(fetchMock, "/plan")[0].searchParams)).toEqual({  // run 4 is asked as before
      channel_id: "UC_synthetic_owned_A", duration_seconds: "125", category_id: "25", publish_weekday: "0", publish_hour: "18" });

    const box = run5.closest('[role="status"]') as HTMLElement;  // the same result box as run 4
    expect(box).not.toBeNull();
    const run4 = within(box).getByText("72%");
    expect(run4.compareDocumentPosition(run5) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(box).getAllByText("Predicted above")[0].parentElement).toHaveTextContent(/Predicted above Confidence: .*Low/);
    expect(box).toHaveTextContent(/Track record: of the 66 test videos with an estimate of 60% to 80%, 36 \(55%\) really were above/);
    expect(within(box).getByRole("heading", { name: "Your choices" })).toBeInTheDocument();

    const line = within(run5);
    expect(line.getByRole("heading", { name: RUN5_LABEL })).toBeInTheDocument();
    expect(run5).toHaveTextContent("58% estimated chance by run 5. ● Predicted above (run 5 threshold 37%)");
    expect(run5).not.toHaveTextContent("Confidence:");
    const reasons = line.getByRole("list", { name: "Run 5 text reasons" }).querySelectorAll("li");
    expect(Array.from(reasons, (li) => li.textContent)).toEqual([
      "▲ Title style (a title of 44 characters) raised the run 5 estimate.",
      "▼ Description style (this channel's typical value) lowered the run 5 estimate. ○ Typical value",
      "▲ Number of tags (4) raised the run 5 estimate.",
    ]);
    expect(line.getAllByText("Typical value")).toHaveLength(1);
    expect(run5).toHaveTextContent("Track record (run 5): of the 120 test videos with an estimate of 40% to 60%, 50 (42%) really were above their channel's baseline.");
    expect(line.getByText(plannedRun5.track_record_note)).toBeInTheDocument();
    const warning = line.getByText(RUN5_WARNING);
    expect(warning.tagName).toBe("STRONG");
    expect(line.getAllByText(/reused test week/)).toHaveLength(2);  // the track record note and the one warning
    expect(card.getByRole("region", { name: "Run 5 estimate" })).not.toHaveTextContent(PLAN_TITLE);

    const improve = card.getByRole("region", { name: "How to improve this plan" });  // still run 4, outside the box
    expect(box).not.toContainElement(improve);
    expect(improve).toHaveTextContent("The best reachable estimate is 40%.");
    expect(improve).not.toHaveTextContent(/run 5/i);

    await user.clear(card.getByLabelText("Number of tags"));  // a blank number of tags is left out of the body
    expect(card.queryByRole("region", { name: "Run 5 estimate" })).not.toBeInTheDocument();
    await user.click(card.getByRole("button", { name: "Estimate" }));
    await card.findByRole("region", { name: "Run 5 estimate" });
    const body = JSON.parse(String(posts(fetchMock)[1].init!.body));
    expect(body).not.toHaveProperty("tag_count");
    expect([body.title, body.description]).toEqual([PLAN_TITLE, PLAN_DESCRIPTION]);
  });

  it("sends an empty title when only the description is filled", async () => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi({ "predictions/plan/run5": { body: plannedRun5 } });
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    await user.type(card.getByLabelText("Description"), PLAN_DESCRIPTION);
    await user.click(card.getByRole("button", { name: "Estimate" }));
    await card.findByRole("region", { name: "Run 5 estimate" });
    expect(JSON.parse(String(posts(fetchMock)[0].init!.body))).toMatchObject({ title: "", description: PLAN_DESCRIPTION });
  });

  it("shows nothing extra when run 5 is not exported", async () => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi();  // no run 5 route: 404 not_found
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    await fillText(user, card);
    await user.click(card.getByRole("button", { name: "Estimate" }));
    expect(await card.findByText("72%")).toBeInTheDocument();
    await waitFor(() => expect(posts(fetchMock)).toHaveLength(1));
    await act(async () => { await Promise.all(fetchMock.mock.results.map((r) => r.value)); await new Promise((r) => setTimeout(r, 20)); });
    expect(card.queryByRole("region", { name: "Run 5 estimate" })).not.toBeInTheDocument();
    expect(card.queryByText(/Run 5|run 5/)).not.toBeInTheDocument();
    expect(card.queryByRole("alert")).not.toBeInTheDocument();
    expect(card.getByRole("region", { name: "How to improve this plan" })).toBeInTheDocument();
  });

  it("shows a run 5 error only inside the run 5 line", async () => {
    const user = userEvent.setup();
    predictionsApi({ "predictions/plan/run5": { status: 503, body: { error: { code: "storage_unavailable", message: "Synthetic: run 5 is temporarily unavailable." } } } });
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    await fillText(user, card);
    await user.click(card.getByRole("button", { name: "Estimate" }));
    const run5 = await card.findByRole("region", { name: "Run 5 estimate" });
    expect(await within(run5).findByRole("alert")).toHaveTextContent("Synthetic: run 5 is temporarily unavailable.");
    expect(card.getAllByRole("alert")).toHaveLength(1);
    expect(run5).not.toHaveTextContent("58%");
    expect(within(run5).getByText(RUN5_WARNING)).toBeInTheDocument();
    expect(card.getByText("72%")).toBeInTheDocument();  // run 4 as before
    expect(card.getByRole("region", { name: "How to improve this plan" })).toBeInTheDocument();
  });

  it("clears the text on channel change and never stores it or puts it in the URL", async () => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi({ "predictions/plan/run5": { body: plannedRun5 } });
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    try {
      renderAt("/c1/predictions");
      const card = within(await screen.findByRole("region", { name: "Plan a video" }));
      setItem.mockClear();
      await fillText(user, card);
      await user.click(card.getByRole("button", { name: "Estimate" }));
      await card.findByRole("region", { name: "Run 5 estimate" });
      expect(setItem).not.toHaveBeenCalled();
      for (const storage of [localStorage, sessionStorage]) {
        const all = Array.from({ length: storage.length }, (_, i) => `${storage.key(i)}=${storage.getItem(storage.key(i)!)}`).join(" ");
        expect(all).not.toContain("Synthetic plan");
        expect(all).not.toContain("Invented first");
      }
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/c1\/predictions$/);
      expect(window.location.href).not.toContain("Synthetic");

      await user.selectOptions(card.getByLabelText("Channel"), "UC_synthetic_owned_C");
      expect(card.queryByRole("region", { name: "Run 5 estimate" })).not.toBeInTheDocument();
      expect(["Title", "Description", "Number of tags"].map((l) => (card.getByLabelText(l) as HTMLInputElement).value)).toEqual(["", "", ""]);
      expect(card.queryByDisplayValue(PLAN_TITLE)).not.toBeInTheDocument();
      expect(setItem).not.toHaveBeenCalled();
      expect(posts(fetchMock)).toHaveLength(1);
    } finally {
      setItem.mockRestore();
    }
  });

  // Suggestions from similar channels (peers.json, display only) ----------------------------------
  const PEER_BLOCK = "Suggestions from similar channels";
  const effect = (practice: string, value: number, verdict: string, typical = false) => ({
    practice, label: practice, value, value_text: String(value), typical_bin: typical, derana_effect: 0.05, peer_effect: 0.05, verdict,
  });
  // Owned Channel A is compared (its suggestions: length 2092 with a note, one emoji, 19:00); C is weak.
  const planPeerChannel = {
    ...peerChannelCompared,
    effects: [
      effect("length", 30, "Works for both"), effect("length", 125, "Unclear", true), effect("length", 300, "Avoid"),
      effect("length", 1350, "Works for both"), effect("length", 2092, "Works for both"),
      effect("hour", 17, "Unclear", true), effect("hour", 18, "Unclear"), effect("hour", 19, "Works for both"), effect("hour", 20, "Unclear"),
      effect("gap", 0.25, "Unclear", true), effect("gap", 1, "Works for both"),
      effect("title_emoji_count", 0, "Unclear", true), effect("title_emoji_count", 1, "Works for both"),
      effect("title_emoji_count", 2, "Works for both"), effect("title_emoji_count", 3, "Unclear"),
    ],
    quintile_edges: {},
  };
  const planPeers = (c: object = peerChannelWeak) => ({ ...peers, channels: [planPeerChannel, c] });
  // How to improve: a length change to a "Works for both" value, an hour change to an "Unclear" one, and a length change
  // to an "Avoid" value with a gap change to a "Works for both" one.
  const belowForPeers = {
    ...plannedBelow,
    improvement: improvement("suggestions", { best_probability: 0.8123, suggestions: [
      suggestion([["length", "Length", "2 min 5 s", "22 min 30 s"]], 0.8123),
      suggestion([["hour", "Publish hour", "18:00–18:59", "20:00–20:59"]], 0.4511, { duration_seconds: 125 }),
      suggestion([["length", "Length", "2 min 5 s", "5 min 0 s"], ["gap", "Time since previous upload", "6.0 hours", "1.0 days"]], 0.6,
        { duration_seconds: 300, publish_hour: 18, days_since_previous_upload: 1 }),
    ] }),
  };

  it("shows the peer suggestions right under the estimate lines, with the plan's own value beside each", async () => {
    const user = userEvent.setup();
    predictionsApi({ "predictions/peers": { body: planPeers() } });
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    await user.click(card.getByRole("button", { name: "Estimate" }));
    const block = await card.findByRole("region", { name: PEER_BLOCK });
    const box = block.closest('[role="status"]') as HTMLElement;  // inside the result box
    expect(box).not.toBeNull();
    expect(within(box).getByText("72%").compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(block.compareDocumentPosition(within(box).getByRole("heading", { name: "Your choices" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const peer = within(block);
    expect(peer.getByRole("heading", { name: PEER_BLOCK })).toBeInTheDocument();
    expect(block).toHaveTextContent("Matched peers: Peer channel E, Peer channel G.");
    expect(block).not.toHaveTextContent("Peer channel I");  // a candidate below 0.5
    const items = Array.from(peer.getByRole("list").children) as HTMLElement[];
    expect(items).toHaveLength(3);
    for (const item of items) expect(within(item).getByText("Works for both")).toBeInTheDocument();
    expect(items[0]).toHaveTextContent("Make the video about 34 min 52 s long instead of about 1 min 56 s");
    expect(items[0]).toHaveTextContent("Your plan: 2 min 5 s, consider 34 min 52 s.");
    expect(within(items[0]).getByText("Exploratory, not pre-registered:").tagName).toBe("EM");  // the note next to its suggestion
    expect(items[0]).toHaveTextContent("Synthetic proxy note.");
    expect(items[1]).toHaveTextContent("Add one emoji to the title");
    expect(items[1]).toHaveTextContent("Your plan: the title was left blank, so the channel's typical value was used (about 0); consider 1.");
    expect(items[2]).toHaveTextContent("Your plan: 18:00–18:59, consider 19:00–19:59.");
    expect(block).toHaveTextContent(PEER_NOTES.causal);  // one line: correlational, not causal
    expect(peer.getByRole("link", { name: "Peer comparison" })).toHaveAttribute("href", "/c1/peers");
    expect(block).not.toHaveTextContent(/organi[sz]ation|UC_/i);

    await user.click(card.getByLabelText("Title"));
    await user.paste("Invented launch \u{1F389}");  // one emoji, typed by the planner
    await user.selectOptions(card.getByLabelText("Publish hour (Colombo)"), "19");
    await user.click(card.getByRole("button", { name: "Estimate" }));
    const again = Array.from(within(await card.findByRole("region", { name: PEER_BLOCK })).getByRole("list").children) as HTMLElement[];
    expect(again[0]).toHaveTextContent("Your plan: 2 min 5 s, consider 34 min 52 s.");
    expect(within(again[1]).getByText("Your plan already does this")).toBeInTheDocument();
    expect(within(again[2]).getByText("Your plan already does this")).toBeInTheDocument();
    expect(again[1]).not.toHaveTextContent("Invented launch");  // never repeats the text
  });

  it("marks the changes of How to improve this plan that peers agree with, and changes no estimate", async () => {
    const user = userEvent.setup();
    const shown = async (exported: boolean) => {
      const fetchMock = predictionsApi({ "predictions/plan": { body: belowForPeers },
        ...(exported ? { "predictions/peers": { body: planPeers() } } : {}) });
      const view = renderAt("/c1/predictions");
      const card = within(await screen.findByRole("region", { name: "Plan a video" }));
      await user.click(card.getByRole("button", { name: "Estimate" }));
      const box = within(await card.findByRole("region", { name: "How to improve this plan" }));
      if (exported) await card.findByRole("region", { name: PEER_BLOCK });
      const items = Array.from(box.getAllByRole("list")[0].children) as HTMLElement[];
      const facts = {
        estimate: card.getByText("25%").closest("p")?.textContent, request: Object.fromEntries(asked(fetchMock, "/plan")[0].searchParams),
        estimates: box.getAllByText(/New estimate/).map((p) => p.textContent), message: box.getByText(/fewest changes first/).textContent,
        changes: items.map((li) => Array.from(li.querySelectorAll(".c1-reasons > li"), (c) => c.textContent?.replace(/\s*\S*\s*Peers agree$/, ""))),
        agree: items.map((li) => Array.from(li.querySelectorAll(".c1-reasons > li"), (c) => within(c as HTMLElement).queryByText("Peers agree") !== null)),
      };
      view.unmount();
      return facts;
    };
    const without = await shown(false);
    const withPeers = await shown(true);
    expect(withPeers.agree).toEqual([[true], [false], [false, true]]);  // length 1350 and gap 1 day; not 20:00 (Unclear) or 300 s (Avoid)
    expect(without.agree).toEqual([[false], [false], [false, false]]);
    const { agree: _a, ...same } = withPeers;
    const { agree: _b, ...before } = without;
    expect(same).toEqual(before);  // the estimate, the request, the suggestions, their order and estimates are unchanged
    expect(before.estimates).toEqual([expect.stringMatching(/^New estimate 81% \(\+56 points\)\. Confidence: .*Medium$/),
      expect.stringMatching(/^New estimate 45%/), expect.stringMatching(/^New estimate 60%/)]);
  });

  it.each([
    ["no similar peer", { ...peerChannelAlone, channel_name: "Owned Channel C" }, "Suggestions from similar channels: none, as no similar channel was found for this channel."],
    ["weak evidence", peerChannelWeak, "Suggestions from similar channels: none, as the evidence from similar channels is weak for this channel (ROC-AUC below 0.55)."],
  ])("says so in one line for a channel with %s, and marks no change", async (_case, c, line) => {
    const user = userEvent.setup();
    predictionsApi({ "predictions/plan": { body: belowForPeers }, "predictions/peers": { body: planPeers(c) } });
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    await user.selectOptions(card.getByLabelText("Channel"), "UC_synthetic_owned_C");
    await user.click(card.getByRole("button", { name: "Estimate" }));
    const block = await card.findByRole("region", { name: PEER_BLOCK });
    expect(block).toHaveTextContent(new RegExp(`^${line.replace(/[().]/g, "\\$&")}$`));
    expect(within(block).queryByRole("list")).not.toBeInTheDocument();
    expect(within(block).queryByText("Works for both")).not.toBeInTheDocument();
    expect(card.getByRole("region", { name: "How to improve this plan" })).not.toHaveTextContent("Peers agree");
  });

  it.each([
    ["not exported", { status: 404, body: { error: { code: "not_found", message: "the peer comparison results are not in the exported files" } } }],
    ["unreadable", { status: 503, body: { error: { code: "storage_unavailable", message: "Synthetic: the peer file cannot be read." } } }],
    ["without this channel", { body: { ...peers, channels: [peerChannelNear] } }],
  ])("shows nothing extra when the peer comparison is %s", async (_case, route) => {
    const user = userEvent.setup();
    const fetchMock = predictionsApi({ "predictions/plan": { body: belowForPeers }, "predictions/peers": route });
    renderAt("/c1/predictions");
    const card = within(await screen.findByRole("region", { name: "Plan a video" }));
    await user.click(card.getByRole("button", { name: "Estimate" }));
    await card.findByRole("region", { name: "How to improve this plan" });
    await waitFor(() => expect(asked(fetchMock, "/predictions/peers")).toHaveLength(1));
    await act(async () => { await Promise.all(fetchMock.mock.results.map((r) => r.value)); await new Promise((r) => setTimeout(r, 20)); });
    expect(card.queryByRole("region", { name: PEER_BLOCK })).not.toBeInTheDocument();
    expect(card.queryByText(/similar channels|Peers agree|Peer channel/)).not.toBeInTheDocument();
    expect(card.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("Component 1 peer suggestions in Plan a video (logic)", () => {
  const facts = { duration_seconds: 125, publish_hour: 18, publish_weekday: 0, days_since_previous_upload: 0.25, title: "", description: "", tags: "" };
  const effect = (practice: string, value: number) => ({ practice, label: practice, value, value_text: String(value), typical_bin: false,
    derana_effect: 0.05, peer_effect: 0.05, verdict: "Works for both" as const });
  const channel = {
    ...(peerChannelNear as unknown as PeerChannel),
    effects: [0, 0.25, 0.5, 0.75, 1].map((v) => effect("title_latin_share", v)).concat([0, 1, 2, 3].map((v) => effect("title_hashtag_count", v))),
    quintile_edges: { description_chars: [280, 1310.8, 1921.6, 2140.8] },
  };
  const near = (channel.suggestions[0] as PeerSuggestion);  // description_chars 1925, typical 1919

  it("puts a value in the comparison's bin: quintile edges, else the nearest compared value", () => {
    expect([1925, 1921.6, 1921, 3000, 0].map((v) => binOf(channel, "description_chars", v))).toEqual([3, 3, 2, 4, 0]);
    expect([0.6, 0.625, 5, -1].map((v) => binOf(channel, "title_latin_share", v))).toEqual([2, 2, 4, 0]);  // a tie keeps the first
    expect(binOf(channel, "title_hashtag_count", 7)).toBe(3);
    expect(binOf(channel, "title_latin_share", NaN)).toBeNull();
    expect(binOf(channel, "tag_count", 4)).toBeNull();  // no edges exported for it
  });

  it("compares the typed text with the suggestion, or says the typical value was used", () => {
    const description = "x".repeat(1924) + "y";  // 1,925 characters: bin 3
    expect(comparePlan(channel, near, { ...facts, description })).toEqual({ kind: "already" });
    expect(comparePlan(channel, near, { ...facts, description: "short" })).toEqual({ kind: "consider", own: "5" });
    expect(comparePlan(channel, near, { ...facts, description: " \n " })).toEqual({ kind: "typical", field: "description" });
    const old = { ...channel, quintile_edges: undefined };  // a peers.json exported before the edges
    expect(comparePlan(old, near, { ...facts, description: "x".repeat(1200) })).toEqual({ kind: "no_bins", own: "1,200" });
    const tags = { ...near, practice: "tag_count" };
    expect(comparePlan(channel, tags, facts)).toEqual({ kind: "typical", field: "tags" });
    expect(planValue("tag_count", { ...facts, tags: "0" })).toEqual({ kind: "value", value: 0 });
    const upper = { ...near, practice: "title_upper_share_latin" };
    expect(comparePlan(channel, upper, { ...facts, title: "\u0dc3\u0dd2\u0d82\u0dc4\u0dbd" })).toEqual({ kind: "nothing_to_count" });
    expect(practiceValueText("gap", 0.014037)).toBe("20 min");
    expect(practiceValueText("title_latin_share", 0.5)).toBe("50%");
    expect(practiceValueText("length", 2092)).toBe("34 min 52 s");
  });

  it("marks a change only when its practice and value are Works for both for a compared channel", () => {
    const c = { ...channel, effects: [effect("length", 1350), { ...effect("hour", 20), verdict: "Unclear" as const }, effect("gap", 0.0140371)] };
    const s = { changes: [], probability: 0.8, gain: 0.5, confidence: "Medium" as const, duration_seconds: 1350, publish_hour: 20, publish_weekday: 0,
      days_since_previous_upload: 0.014037 };
    const change = (feature: "length" | "hour" | "weekday" | "gap") => ({ feature, label: feature, old: "a", new: "b" });
    expect(peersAgree(c, change("length"), s)).toBe(true);
    expect(peersAgree(c, change("hour"), s)).toBe(false);
    expect(peersAgree(c, change("gap"), s)).toBe(true);  // the same grid value, rounded to 6 decimals in the export
    expect(peersAgree(c, change("length"), { ...s, duration_seconds: 1351 })).toBe(false);
    expect(peersAgree({ ...c, status: "weak" }, change("length"), s)).toBe(false);
    expect(peersAgree(undefined, change("length"), s)).toBe(false);
  });

  it("gives the same text-style values as the Python code on every invented case", () => {
    expect(textCases.titles.length).toBeGreaterThan(150);
    for (const { text, features } of textCases.titles) {
      const mine = titleFeatures(text) as Record<string, number>;
      for (const [k, v] of Object.entries(features)) expect(Number.isNaN(mine[k]) ? null : mine[k], k).toBe(v);
    }
    for (const { text, features } of textCases.descriptions) {
      const mine = descriptionFeatures(text) as Record<string, number>;
      for (const [k, v] of Object.entries(features)) expect(mine[k], k).toBe(v);
    }
  });
});

describe("Component 1 Holdout validation", () => {
  it("shows the primary metric with its interval next to the Derana test, overall ROC-AUC and the comparison", async () => {
    const fetchMock = api({ holdout: { body: holdout } });
    renderAt("/c1/holdout");
    const cards = await screen.findByRole("region", { name: "Holdout results" });
    expect(screen.getByRole("heading", { name: "Holdout validation" })).toBeInTheDocument();
    for (const value of ["0.555", "0.702", "0.641", "+0.003", "560"]) expect(within(cards).getByText(value)).toBeInTheDocument();
    expect(cards).toHaveTextContent("Mean ROC-AUC per channel over 8 channels; 95% interval 0.480 to 0.619");
    expect(cards).toHaveTextContent("6 Derana channels; described for comparison, not tested");
    expect(cards).toHaveTextContent("traditional pooling 0.629");
    expect(cards).toHaveTextContent("95% interval −0.072 to +0.079");
    expect(cards).toHaveTextContent("269 above their own channel's baseline (48%)");
    const intro = screen.getByRole("region", { name: "About this test" });
    expect(intro).toHaveTextContent("tested on 15 channels of another media network the models never saw");
    expect(intro).toHaveTextContent("30 Nov 2026 to 5 Dec 2026: 560 could be scored, from 12 of those channels, and 8 channels");
    const urls = fetchMock.mock.calls.map((c) => String(c[0]));
    expect(urls).toEqual([`${API_BASE_URL}/api/v1/component-1/holdout`]);
  });

  it("shows both pre-registered rules as not met, and that they were fixed before any holdout data was read", async () => {
    api({ holdout: { body: holdout } });
    renderAt("/c1/holdout");
    expect(await screen.findByText("Pre-registered rules not met: 2 of 2")).toBeInTheDocument();
    const rules = screen.getByRole("region", { name: "Pre-registered rules" });
    expect(within(rules).getAllByText("Not met")).toHaveLength(2);
    expect(within(rules).queryByText("Met")).not.toBeInTheDocument();
    expect(rules).toHaveTextContent("The lower end of its 95% interval is above 0.5. Lower end of the interval: 0.480.");
    expect(rules).toHaveTextContent("Interval: −0.072 to +0.079.");
    expect(rules).toHaveTextContent("pushed to GitHub before any holdout data was read");
    expect(rules).toHaveTextContent("The test ran once (commit 1aab2b7)");
    expect(rules).toHaveTextContent("Neither rule is met");
  });

  it("says so when a rule is met, without claiming that neither is", async () => {
    api({ holdout: { body: { ...holdout, rules: [holdout.rules[0], { ...holdout.rules[1], met: true }] } } });
    renderAt("/c1/holdout");
    expect(await screen.findByText("Pre-registered rules not met: 1 of 2")).toBeInTheDocument();
    const rules = screen.getByRole("region", { name: "Pre-registered rules" });
    expect(within(rules).getByText("Met")).toBeInTheDocument();
    expect(rules).not.toHaveTextContent("Neither rule is met");
  });

  it("compares the models and the classes with the majority baseline", async () => {
    api({ holdout: { body: holdout } });
    renderAt("/c1/holdout");
    const models = await screen.findByRole("region", { name: "Models on the holdout channels" });
    expect(within(models).getByRole("row", { name: /Similarity-weighted \(most similar Derana channel\) 0\.555 0\.641 0\.655/ })).toBeInTheDocument();
    expect(within(models).getByRole("row", { name: /Traditional pooling 0\.553 0\.629 0\.647/ })).toBeInTheDocument();
    expect(within(models).getByRole("row", { name: /Channel-only \(a constant here\) 0\.500 0\.500 0\.480/ })).toBeInTheDocument();
    const classes = screen.getByRole("region", { name: "Predicted class on the holdout channels" });
    expect(within(classes).getByRole("row", { name: /^Similarity-weighted 40% 0\.589 0\.585 0\.587 0\.487 0\.533$/ })).toBeInTheDocument();
    expect(within(classes).getByRole("row", { name: /^Majority class .* 0% 0\.520 0\.500 undefined 0\.000 0\.000$/ })).toBeInTheDocument();
    expect(screen.getByText(/from a chance of 0\.432 on, .* not re-tuned\. Always predicting “above baseline” would give F1 0\.649/)).toBeInTheDocument();
  });

  it("lists the channels by number only, with their Derana neighbour", async () => {
    api({ holdout: { body: holdout } });
    renderAt("/c1/holdout");
    const table = await screen.findByRole("region", { name: "Holdout channels by number" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getByRole("rowheader").textContent)).toEqual(["Channel 1", "Channel 2", "Channel 3"]);
    expect(rows[0]).toHaveTextContent("No, too few");
    expect(within(rows[0]).getAllByText("—")).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Owned Channel B");
    expect(rows[2]).toHaveTextContent("Yes");
    expect(rows[2]).toHaveTextContent("0.000");
    expect(within(table).queryByRole("link")).not.toBeInTheDocument();
    const limits = screen.getByRole("complementary", { name: "Research limitations" });
    expect(limits).toHaveTextContent("The export has 15 channels; 12 had scored videos and only 8 count in the primary metric.");
    expect(limits).toHaveTextContent("5,000 resamples, seed 42");
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/\bUC[\w-]{22}/); // no channel id
    expect(text).not.toMatch(/organi[sz]ation/i);
  });

  it("has no run 5 block when the export has none", async () => {
    api({ holdout: { body: holdout } });
    renderAt("/c1/holdout");
    await screen.findByRole("region", { name: "Holdout channels by number" });
    expect(screen.queryByRole("region", { name: "Second look with text-style features (run 5, secondary)" })).not.toBeInTheDocument();
    expect(screen.queryByText("The result above stays primary")).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/run 5/i);
  });

  it("shows the run 5 second look after the limitations, secondary, with both warnings in bold", async () => {
    api({ holdout: { body: { ...holdout, run5: holdoutRun5 } } });
    renderAt("/c1/holdout");
    const block = await screen.findByRole("region", { name: "Second look with text-style features (run 5, secondary)" });
    expect(within(block).getByRole("heading", { name: "Second look with text-style features (run 5, secondary)" })).toBeInTheDocument();
    expect(within(block).getByText("The result above stays primary")).toBeInTheDocument();
    const limits = screen.getByRole("complementary", { name: "Research limitations" });
    const table = screen.getByRole("region", { name: "Holdout channels by number" });
    for (const before of [limits, table]) expect(before.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const warnings = within(block).getByRole("complementary", { name: "Holdout run 5 warnings" });
    for (const text of [HOLDOUT_SEEN, HOLDOUT_TEXT]) expect(within(warnings).getByText(text).tagName).toBe("STRONG");
    expect(block).toHaveTextContent("The same 560 holdout videos, scored once more with the run 5 models");
    expect(block).toHaveTextContent("docs/component_1_run5_plan.md, “Holdout run 5 (secondary)”");
    expect(block).toHaveTextContent("commit 9999999");
    // The original result is unchanged: its badge, its rules and its text.
    expect(screen.getByText("Pre-registered rules not met: 2 of 2")).toBeInTheDocument();
    const rules = screen.getByRole("region", { name: "Pre-registered rules" });
    expect(within(rules).getAllByText("Not met")).toHaveLength(2);
    expect(within(rules).queryByText("Met")).not.toBeInTheDocument();
    expect(rules).toHaveTextContent("Neither rule is met");
    expect(rules).not.toHaveTextContent(/run 5/i);
  });

  it("shows the three run 5 rules with values and intervals, and that the met rule does not overturn the original", async () => {
    api({ holdout: { body: { ...holdout, run5: holdoutRun5 } } });
    renderAt("/c1/holdout");
    const list = await screen.findByRole("list", { name: "Holdout run 5 rules" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("Met");
    expect(items[0]).toHaveTextContent("B generalizes (run 5)");
    expect(items[0]).toHaveTextContent("The lower end of B's 95% interval is above 0.5. B (run 5): 0.606, 95% interval 0.523 to 0.680.");
    expect(items[0]).toHaveTextContent("A second look at videos seen before: it does not overturn the original “not met” above.");
    expect(items[1]).toHaveTextContent("Not met");
    expect(items[1]).toHaveTextContent("Similarity helps on the holdout (run 5)");
    expect(items[1]).toHaveTextContent("Estimate +0.054, 95% interval −0.021 to +0.131.");
    expect(items[2]).toHaveTextContent("Not met");
    expect(items[2]).toHaveTextContent("Text-style features help on the holdout");
    expect(items[2]).toHaveTextContent("Estimate +0.051, 95% interval −0.043 to +0.145.");
    for (const item of items.slice(1)) expect(item).not.toHaveTextContent("does not overturn");
  });

  it("does not say the met rule overturns anything when the original rule was met", async () => {
    api({ holdout: { body: { ...holdout, rules: [{ ...holdout.rules[0], met: true }, holdout.rules[1]], run5: holdoutRun5 } } });
    renderAt("/c1/holdout");
    const list = await screen.findByRole("list", { name: "Holdout run 5 rules" });
    expect(list).not.toHaveTextContent("does not overturn");
  });

  it("notes the overall ROC-AUC and the threshold as exploratory", async () => {
    api({ holdout: { body: { ...holdout, run5: holdoutRun5 } } });
    renderAt("/c1/holdout");
    const block = await screen.findByRole("region", { name: "Second look with text-style features (run 5, secondary)" });
    expect(block).toHaveTextContent("Exploratory, not pre-registered: the ROC-AUC of B over all 560 holdout videos fell from 0.641 (run 4) to 0.579 (run 5), while the primary metric rose from 0.555 to 0.606.");
    expect(block).toHaveTextContent("Exploratory, not pre-registered: at the run 5 threshold 0.372 (Derana validation week, not re-tuned), B predicts 75% of holdout videos as above baseline, and its accuracy (0.500) is below that of always saying “not above” (0.520).");
    expect(block).toHaveTextContent("5,000 resamples, seed 42, paired");
  });

  it("lists the run 5 channels by number only, with the same neighbours as above and the small-channel note", async () => {
    api({ holdout: { body: { ...holdout, run5: holdoutRun5 } } });
    renderAt("/c1/holdout");
    const table = await screen.findByRole("region", { name: "Holdout channels by number, run 5" });
    const header = within(table).getAllByRole("columnheader").map((h) => h.textContent);
    expect(header).toEqual(["Channel", "Videos", "In primary metric", "ROC-AUC, B (run 5)", "ROC-AUC, B (run 4)", "ROC-AUC, A (run 5)"]);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getByRole("rowheader").textContent)).toEqual(["Channel 1", "Channel 2", "Channel 3"]);
    expect(rows[0]).toHaveTextContent("No, too few");
    expect(within(rows[0]).getAllByText("—")).toHaveLength(3);
    expect(rows[2]).toHaveTextContent(/^Channel 3\s*12\s*● Yes\s*0\.500\s*0\.000\s*0\.400$/);
    expect(table).not.toHaveTextContent("Owned Channel");
    const block = screen.getByRole("region", { name: "Second look with text-style features (run 5, secondary)" });
    expect(block).toHaveTextContent("Same neighbours as above: each channel was scored by the run 5 model of the same Derana channel as in the original test.");
    expect(block).toHaveTextContent("Exploratory, not pre-registered: channel 3 (12 videos) went from 0.000 to 0.500, which alone moves the mean by +0.063 of the +0.051 change. The other 7 counted channels average 0.621 with run 5 and 0.635 with run 4.");
    expect(within(block).queryByText(/Owned Channel/)).not.toBeInTheDocument();
  });

  it("shows the run 5 block without a small-channel note when there is none", async () => {
    api({ holdout: { body: { ...holdout, run5: { ...holdoutRun5, small_channel: null } } } });
    renderAt("/c1/holdout");
    const block = await screen.findByRole("region", { name: "Second look with text-style features (run 5, secondary)" });
    expect(block).not.toHaveTextContent("alone moves the mean");
    expect(block).toHaveTextContent("Same neighbours as above");
  });

  it("refuses a run 5 block of the wrong shape", async () => {
    api({ holdout: { body: { ...holdout, run5: { ...holdoutRun5, rules: [{ rule: "text_helps", met: "yes" }] } } } });
    renderAt("/c1/holdout");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows an error without any numbers when the results cannot be read or were not exported", async () => {
    api({ holdout: { status: 503, body: { error: { code: "storage_unavailable", message: "The Component 1 predictions could not be read on this server." } } } });
    const { unmount } = renderAt("/c1/holdout");
    expect(await screen.findByRole("alert")).toHaveTextContent("Component 1 holdout test could not be loaded");
    expect(screen.queryByRole("region", { name: "Holdout results" })).not.toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    unmount();
    api({ holdout: { status: 404, body: { error: { code: "not_found", message: "the holdout test results are not in the exported files" } } } });
    renderAt("/c1/holdout");
    expect(await screen.findByRole("alert")).toHaveTextContent("not in the exported files");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});

describe("Component 1 Peer comparison", () => {
  it("shows the four notes in bold, the counts, and opens on the first compared channel", async () => {
    const fetchMock = api({ "predictions/peers": { body: peers } });
    renderAt("/c1/peers");
    const notes = await screen.findByRole("complementary", { name: "Peer comparison notes" });
    expect(screen.getByRole("heading", { name: "Peer comparison", level: 1 })).toBeInTheDocument();
    for (const text of Object.values(PEER_NOTES)) expect(within(notes).getByText(text).tagName).toBe("STRONG");
    const cards = screen.getByRole("region", { name: "Peer comparison results" });
    for (const [label, value] of [["Derana channels", "4"], ["With a similar peer", "3 of 4"], ["Peer channels", "15"],
      ["Labelled peer videos", "31,443"], ["Suggestions", "4"]]) {
      expect(within(cards).getByText(label).parentElement).toHaveTextContent(`${label}${value}`);
    }
    expect(cards).toHaveTextContent("1 with no similar peer");
    const intro = screen.getByRole("region", { name: "About this comparison" });
    expect(intro).toHaveTextContent("up to 3 similar public channels out of 15");
    expect(intro).toHaveTextContent("more than +2.0 pp in both models");
    expect(intro).toHaveTextContent("docs/component_1_peer_plan.md) and the comparison ran once (commit e0a4e85)");
    expect(screen.getByLabelText("Derana channel")).toHaveValue("Owned Channel A");
    const urls = fetchMock.mock.calls.map((c) => String(c[0]));
    expect(urls).toEqual([`${API_BASE_URL}/api/v1/component-1/predictions/peers`]);
  });

  it("shows the matched peers with similarity, the peer model check and three suggestions in plain words", async () => {
    api({ "predictions/peers": { body: peers } });
    renderAt("/c1/peers");
    const matched = await screen.findByRole("region", { name: "Matched peers" });
    const list = within(matched).getByRole("list", { name: "Peers matched with Owned Channel A" });
    expect(within(list).getAllByRole("listitem").map((li) => li.textContent)).toEqual(
      ["Peer channel E similarity 0.954", "Peer channel G similarity 0.953"]);
    expect(matched).toHaveTextContent("Not matched (below 0.5): Peer channel I (0.496).");
    const check = screen.getByRole("region", { name: "Peer model check" });
    expect(check).toHaveTextContent("Peer check passed");
    expect(check).toHaveTextContent("ROC-AUC on the newest peer videos0.744");
    expect(check).toHaveTextContent("2,949 (1,473 above their peer baseline)");
    expect(check).toHaveTextContent("Older peer videos trained on12,625");
    const items = within(screen.getByRole("list", { name: "Suggestions for Owned Channel A" })).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    for (const item of items) expect(within(item).getByText("Works for both")).toBeInTheDocument();
    expect(items[0]).toHaveTextContent("Make the video about 34 min 52 s long instead of about 1 min 56 s");
    expect(items[0]).toHaveTextContent("Video length: Derana model +29.3 pp · peer model +28.8 pp");
    expect(items[1]).toHaveTextContent("Add one emoji to the title");
    expect(items[1]).toHaveTextContent("Emoji in the title: Derana model +14.4 pp · peer model +28.6 pp");
    expect(items[2]).toHaveTextContent("Publish at 19:00–19:59 instead of 17:00–17:59");
    // The length note sits next to the length suggestion only.
    expect(items[0]).toHaveTextContent(LENGTH_NOTE);
    expect(within(items[0]).getByText("Exploratory, not pre-registered:").tagName).toBe("EM");
    for (const item of items.slice(1)) expect(item).not.toHaveTextContent("Exploratory");
    expect(screen.getByRole("region", { name: "Suggestions" })).toHaveTextContent("compared by direction only");
  });

  it("shows the four class counts and every compared value", async () => {
    api({ "predictions/peers": { body: peers } });
    renderAt("/c1/peers");
    const classes = await screen.findByRole("region", { name: "Classes of the compared values" });
    for (const [name, n] of [["Works for both", "17"], ["Peer only", "16"], ["Avoid", "19"], ["Unclear", "70"]]) {
      expect(within(classes).getByText(name, { selector: "dt" }).parentElement).toHaveTextContent(`${name}${n}`);
    }
    expect(within(classes).getByText("All compared practice values (3)")).toBeInTheDocument();
    const table = within(classes).getByRole("region", { name: "Compared practice values of Owned Channel A" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      "Publish hour17:00–17:59 (typical)+8.4 pp+9.4 ppUnclear",
      "Publish hour19:00–19:59+8.4 pp+9.4 ppWorks for both",
      "Publish hour03:00–03:59−3.0 pp−5.0 ppAvoid",
    ]);
  });

  it("switches channel: no similar peer, weak peer evidence, and the near-typical note next to its suggestion", async () => {
    const user = userEvent.setup();
    api({ "predictions/peers": { body: peers } });
    renderAt("/c1/peers");
    await screen.findByRole("region", { name: "Matched peers" });
    await user.selectOptions(screen.getByLabelText("Derana channel"), "Owned Channel B | English");
    const matched = screen.getByRole("region", { name: "Matched peers" });
    expect(matched).toHaveTextContent("No similar peer: none of the 15 peer channels reached a similarity of 0.5.");
    expect(matched).toHaveTextContent("Closest candidates (all below 0.5): Peer channel L (0.408), Peer channel J (0.069).");
    expect(screen.getByRole("region", { name: "Peer model check" })).toHaveTextContent("Not run: this channel has no similar peer");
    expect(screen.getByRole("region", { name: "Suggestions" })).toHaveTextContent("No suggestions: this channel has no similar peer.");
    expect(screen.getByRole("region", { name: "Classes of the compared values" })).toHaveTextContent("Not compared");
    expect(screen.queryByRole("list", { name: /^Suggestions for/ })).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Derana channel"), "Owned Channel C");
    const check = screen.getByRole("region", { name: "Peer model check" });
    expect(check).toHaveTextContent("Weak peer evidence");
    expect(check).toHaveTextContent("0.520");
    expect(check).toHaveTextContent("Here: ROC-AUC below 0.55.");
    expect(screen.getByRole("region", { name: "Suggestions" })).toHaveTextContent("No suggestions: the peer evidence for this channel is weak.");

    await user.selectOptions(screen.getByLabelText("Derana channel"), "Owned Channel D");
    const items = within(screen.getByRole("list", { name: "Suggestions for Owned Channel D" })).getAllByRole("listitem");
    expect(items).toHaveLength(1);
    expect(items[0]).toHaveTextContent("Use a description of about 1,925 characters instead of about 1,919");
    expect(items[0]).toHaveTextContent(NEAR_NOTE);
  });

  it("lists every Derana channel in an overview table, with the limitations", async () => {
    api({ "predictions/peers": { body: peers } });
    renderAt("/c1/peers");
    const table = await screen.findByRole("region", { name: "Peer comparison by Derana channel" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getByRole("rowheader").textContent)).toEqual(
      ["Owned Channel B | English", "Owned Channel A", "Owned Channel C", "Owned Channel D"]);
    expect(rows[0]).toHaveTextContent(/^Owned Channel B \| English\s*No similar peer\s*—\s*○ No similar peer\s*—\s*0$/);
    expect(rows[1]).toHaveTextContent(/^Owned Channel A\s*Peer channel E \(0\.954\), Peer channel G \(0\.953\)\s*0\.744\s*● Peer check passed\s*17\s*3$/);
    expect(rows[2]).toHaveTextContent("Weak peer evidence");
    const limits = screen.getByRole("complementary", { name: "Research limitations" });
    expect(limits).toHaveTextContent("One practice at a time: each effect changes one practice while all the others stay fixed.");
    expect(limits).toHaveTextContent("at most 3 per channel, from 15 in all; 1 of the 4 Derana channels have none.");
    expect(limits).toHaveTextContent("(+2.0 pp, a similarity of 0.5, a check ROC-AUC of 0.55) were fixed in advance");
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/\bUC[\w-]{22}/); // no channel id
    expect(text).not.toMatch(/organi[sz]ation/i);
  });

  it("refuses an answer that names a peer other than by letter", async () => {
    const named = { ...peerChannelCompared, candidates: [{ rank: 1, peer: "A Real Channel Name", similarity: 0.9, matched: true }] };
    api({ "predictions/peers": { body: { ...peers, channels: [named] } } });
    renderAt("/c1/peers");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent("A Real Channel Name");
  });

  it("shows an error without any numbers when the results cannot be read or were not exported", async () => {
    api({ "predictions/peers": { status: 404, body: { error: { code: "not_found", message: "the peer comparison results are not in the exported files" } } } });
    renderAt("/c1/peers");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Component 1 peer comparison: not available");
    expect(alert).toHaveTextContent("not in the exported files");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Peer comparison results" })).not.toBeInTheDocument();
  });
});

describe("Component 1 routes", () => {
  it.each([
    ["/c1/growth-prediction", "/c1/predictions"],
    ["/c1/growth-evaluation", "/c1/methodology"],
    ["/c1/niche-pooling", "/c1/methodology"],
    ["/c1/unknown", "/c1/collection"],
  ])("redirects %s to %s", async (from, to) => {
    api({ collection: { body: collection }, channels: { body: channels }, predictions: { body: predictions } });
    renderAt(from);
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(to));
  });
});
