import { useState } from "react";
import { HorizontalBarChart } from "../../../components/charts/BarChart";
import { ErrorState, Loading } from "../../../components/common/States";
import { Badge, Card, Notice, PageHeader, Pager, Select, StatCard, StatGrid, TableWrap } from "../../../components/common/ui";
import { useApi } from "../../../hooks/useApi";
import { DASH, int, num, pct } from "../../../utils/format";
import { getPredictedVideos, getPredictions, type PredictedVideo, type PredictionsResponse, type TestedChannel, type TrackRecord } from "../api";
import { colomboTime } from "../components/AsOfLabel";
import { C1_EYEBROW } from "../components/C1States";
import { ChannelIndicatorTable, INDICATOR_HEADERS, IndicatorCells, IndicatorNote } from "../components/Indicators";
import { Opportunities } from "../components/Opportunities";
import { PlanVideo } from "../components/PlanVideo";
import { lengthText, ReasonList } from "../components/ReasonList";
import { Run5Card } from "../components/Run5Card";
import { ClassBadge, ConfidenceBadge, HowToRead } from "../components/Verdict";

const PAGE = 20;
const VIEWS = [{ value: "reasons", label: "Top 3 reasons" }, { value: "indicators", label: "Normalized indicators" }];
const day = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const signed = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(3)}`;

function Summary({ data }: { data: PredictionsResponse }) {
  const { strategies, comparisons, test_period: period } = data.summary;
  const of = (name: string) => strategies.find((s) => s.strategy === name);
  const ours = of("similarity_weighted");
  const own = of("channel_only");
  const pooled = of("traditional_pooled");
  const against = (name: string) => comparisons.find((c) => c.evaluation === "test" && c.against === name);
  const tests = [["the channel-only model", against("channel_only")], ["traditional pooling", against("traditional_pooled")]] as const;
  const unclear = tests.every(([, c]) => c !== undefined && c.low <= 0 && c.high >= 0);
  return (
    <>
      <StatGrid label="Final test results">
        <StatCard label="Similarity-weighted model" value={num(ours?.test)} hint="Mean ROC-AUC per channel, the primary metric" />
        <StatCard label="Channel-only model" value={num(own?.test)} hint="Same metric: one model per channel" />
        <StatCard label="Traditional pooling" value={num(pooled?.test)} hint="Same metric: all channels weighted equally" />
        <StatCard label="Cold start" value={num(ours?.cold_start)}
          hint={`Channel history hidden. Channel-only ${num(own?.cold_start)}, traditional pooling ${num(pooled?.cold_start)}`} />
        <StatCard label="Test videos" value={int(period.videos)}
          hint={`${day(period.first_day)} to ${day(period.last_day)}, ${period.channels} channels; the metric averages the ${period.channels_in_metric} with at least 10 videos`} />
      </StatGrid>
      <Notice>
        <strong>{unclear ? "The differences are not statistically significant." : "Read the differences with their ranges."}</strong>{" "}
        {tests.map(([name, c]) => c && `Against ${name}: ${signed(c.difference)} (95% interval ${signed(c.low)} to ${signed(c.high)}).`).filter(Boolean).join(" ")}{" "}
        {unclear && "Both intervals include zero, so this test does not show that the similarity-weighted model is better. "}
        ROC-AUC is the chance that the model ranks an above-baseline video over another one; 0.5 is guessing. The test period
        was also seen once in an early exploratory run, before the models were redesigned.
      </Notice>
    </>
  );
}

function VideoTable({ videos, name, view }: { videos: PredictedVideo[]; name: string; view: string }) {
  const [offset, setOffset] = useState(0);
  return (
    <>
      <TableWrap label={`Test videos of ${name}`}>
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Published</th>
              <th scope="col">Length</th>
              <th scope="col" className="c1-num">Chance</th>
              <th scope="col">Predicted</th>
              <th scope="col">Confidence</th>
              <th scope="col">Actual result</th>
              <th scope="col" className="c1-num">7-day views</th>
              {view === "reasons" ? <th scope="col">Top 3 reasons</th>
                : INDICATOR_HEADERS.map((h) => <th scope="col" className="c1-num" key={h}>{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {videos.slice(offset, offset + PAGE).map((v) => (
              <tr key={v.video_id}>
                <th scope="row" className="c1-nowrap">
                  <a href={`https://www.youtube.com/watch?v=${encodeURIComponent(v.video_id)}`} target="_blank" rel="noreferrer">{colomboTime(v.published_at)}</a>
                </th>
                <td className="c1-nowrap">{v.duration_seconds === null ? DASH : lengthText(v.duration_seconds)}</td>
                <td className="c1-num">{pct(v.probability)}</td>
                <td className="c1-nowrap"><ClassBadge above={v.predicted_above} short /></td>
                <td><ConfidenceBadge level={v.confidence} /></td>
                <td>{v.above_baseline ? <Badge tone="ok">Above baseline</Badge> : <Badge tone="neutral">Not above</Badge>}</td>
                <td className="c1-num">{int(v.views_7_days)}<span className="c1-change__since">usual: {int(v.usual_views_7_days)}</span></td>
                {view === "reasons" ? <td className="c1-reason-cell"><ReasonList reasons={v.reasons} /></td> : <IndicatorCells values={v.indicators} />}
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <Pager total={videos.length} limit={PAGE} offset={offset} onChange={setOffset} />
      {view === "indicators" && <IndicatorNote />}
    </>
  );
}

function ChannelVideos({ channel, view }: { channel: TestedChannel; view: string }) {
  const state = useApi((signal) => getPredictedVideos(channel.channel_id, signal), [channel.channel_id]);
  return (
    <>
      <p className="c1-channel-line">{int(channel.test_videos)} test videos, {int(channel.above_baseline)} above the channel's baseline.{" "}
        {channel.roc_auc === null ? <strong>Too few test videos to judge the model on this channel.</strong>
          : <>ROC-AUC on this channel: <strong>{num(channel.roc_auc)}</strong>.</>}</p>
      {(state.status === "idle" || state.status === "loading") && <Loading variant="table" rows={6} label="Loading test videos…" />}
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="Test videos" />}
      {state.status === "success" && <VideoTable videos={state.data.videos} name={channel.channel_name} view={view} />}
    </>
  );
}

function ChannelResults({ channels }: { channels: TestedChannel[] }) {
  const [selected, setSelected] = useState(channels[0]?.channel_id ?? "");
  const [view, setView] = useState("reasons");
  const channel = channels.find((c) => c.channel_id === selected);
  return (
    <Card title="Test videos per channel"
      info="Every video was scored from what was known when it was published. The result is its views after 7 days against its usual level, the median of the channel's earlier videos. Times are Asia/Colombo; each one links to the video.">
      <div className="c1-selects">
        <Select id="c1-results-channel" label="Channel with test videos" value={selected} onChange={setSelected}
          options={channels.map((c) => ({ value: c.channel_id, label: `${c.channel_name} (${c.test_videos})` }))} />
        <Select id="c1-results-view" label="Show per video" value={view} onChange={setView} options={VIEWS} />
      </div>
      {channel && <ChannelVideos key={channel.channel_id} channel={channel} view={view} />}
    </Card>
  );
}

function Importance({ data }: { data: PredictionsResponse }) {
  const largest = [...data.channels].sort((a, b) => b.test_videos - a.test_videos)[0];
  const max = Math.ceil(Math.max(...data.importance.map((i) => i.value), 0.1) * 10) / 10;
  return (
    <Card title="What the model looks at">
      <HorizontalBarChart title="Average size of each reason's push (SHAP)" unit="log-odds" max={max} format={(v) => v.toFixed(2)}
        bars={data.importance.map((i) => ({ key: i.reason, label: i.label, value: i.value }))} />
      <p className="muted c1-note">A longer bar means the model relies on it more. This describes the model, not what causes views.
        {largest && ` ${largest.channel_name} has ${int(largest.test_videos)} of the ${int(data.summary.test_period.videos)} test videos, so it shapes this chart the most.`}</p>
    </Card>
  );
}

function Trust({ rows }: { rows: TrackRecord[] }) {
  return (
    <Card title="How often the predicted chances came true">
      <TableWrap label="Predicted chance against the actual results">
        <table className="table table--compact">
          <thead><tr><th scope="col">Predicted chance</th><th scope="col" className="c1-num">Test videos</th><th scope="col" className="c1-num">Really above baseline</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.low}>
                <th scope="row">{pct(r.low)} to {pct(r.high)}</th>
                <td className="c1-num">{int(r.videos)}</td>
                <td className="c1-num">{r.videos ? `${int(r.above_baseline)} (${pct(r.above_baseline / r.videos)})` : DASH}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
    </Card>
  );
}

export function PredictionsPage() {
  const state = useApi((signal) => getPredictions(signal), []);
  return (
    <div className="c1-page">
      <PageHeader eyebrow={C1_EYEBROW} title="Predictions"
        description="Will a video beat its own channel's usual views after 7 days? Results of the final test, the top opportunities per channel, and an estimate for a video you are planning." />
      {(state.status === "idle" || state.status === "loading") && <Loading variant="cards" rows={5} label="Loading predictions…" />}
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="Component 1 predictions" />}
      {state.status === "success" && (
        <>
          <p className="c1-asof">Data up to {day(state.data.data_up_to)} · saved results of the final run, not updated nightly</p>
          <Summary data={state.data} />
          <ChannelResults channels={state.data.channels} />
          <div className="c1-columns">
            <Importance data={state.data} />
            <Trust rows={state.data.track_record} />
          </div>
          <Run5Card />
          <HowToRead data={state.data} />
          <Opportunities channels={state.data.plan.channels} />
          <PlanVideo options={state.data.plan} />
          <ChannelIndicatorTable channels={state.data.indicators} />
        </>
      )}
    </div>
  );
}
