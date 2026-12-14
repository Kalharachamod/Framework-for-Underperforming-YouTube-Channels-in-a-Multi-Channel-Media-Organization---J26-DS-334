/**
 * Component 1 dashboard pages with a mocked API (synthetic owned channels only; no backend).
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { C1Routes } from "../src/features/component_1/C1Routes";
import { API_BASE_URL } from "../src/services/apiClient";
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

type Routes1 = Partial<Record<"collection" | "channels", { status?: number; body: unknown }>>;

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
    expect(await screen.findByText("Results in development")).toBeInTheDocument();
    expect(screen.getByText("Models are trained and the final test is done. Results will appear here with the Predictions page (24–26 Dec).")).toBeInTheDocument();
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
      "15–19 Dec 2026Research paperin progress",
      "22 Dec 2026Holdout test on unseen channelsplanned",
      "24–26 Dec 2026Predictions page on the dashboardplanned",
      "Jan 2027Final report and presentationplanned",
    ]);
    expect(within(timeline).getAllByText("done")).toHaveLength(5);
    expect(within(timeline).getAllByText("in progress")).toHaveLength(1);
    expect(within(timeline).getAllByText("planned")).toHaveLength(3);
    expect(within(timeline).queryByText(/catalogue/i)).not.toBeInTheDocument();
    const text = document.body.textContent ?? "";
    expect(text).not.toMatch(/%/);
    expect(text).not.toMatch(/\d\.\d/);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("Component 1 routes", () => {
  it.each([
    ["/c1/growth-prediction", "/c1/portfolio"],
    ["/c1/growth-evaluation", "/c1/methodology"],
    ["/c1/niche-pooling", "/c1/methodology"],
    ["/c1/unknown", "/c1/collection"],
  ])("redirects %s to %s", async (from, to) => {
    api({ collection: { body: collection }, channels: { body: channels } });
    renderAt(from);
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(to));
  });
});
