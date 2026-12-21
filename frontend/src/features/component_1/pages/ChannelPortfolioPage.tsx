import { Card, Notice, PageHeader, TableWrap } from "../../../components/common/ui";
import { ErrorState, Loading } from "../../../components/common/States";
import { useApi } from "../../../hooks/useApi";
import { DASH, int, num } from "../../../utils/format";
import { getChannels, type ChannelRow, type ChannelsResponse } from "../api";
import { AsOfLabel, colomboDay, colomboTime } from "../components/AsOfLabel";
import { C1_EYEBROW, NoSnapshots, NotConfigured } from "../components/C1States";
import { TrendLine } from "../components/TrendLine";

function Change({ value, since }: { value: number | null; since: string | null }) {
  if (value === null) return <span className="muted">{DASH}</span>;
  const tone = value > 0 ? "c1-change--up" : value < 0 ? "c1-change--down" : "";
  return (
    <span className={`c1-change ${tone}`} title={since ? `Since the snapshot of ${colomboTime(since)} Asia/Colombo` : undefined}>
      {value > 0 ? "+" : ""}{int(value)}
      {since && <span className="c1-change__since"> since {colomboDay(since)}</span>}
    </span>
  );
}

function ChannelTable({ rows }: { rows: ChannelRow[] }) {
  return (
    <TableWrap label="Derana channel portfolio">
      <table className="table table--compact">
        <thead>
          <tr>
            <th scope="col">Channel</th>
            <th scope="col" className="c1-num">Subscribers</th>
            <th scope="col" className="c1-num">Total views</th>
            <th scope="col" className="c1-num">Videos</th>
            <th scope="col" className="c1-num">Views per subscriber</th>
            <th scope="col" className="c1-num">Views gained</th>
            <th scope="col" className="c1-num">Subscribers gained</th>
            <th scope="col">Daily views, 60 days</th>
            <th scope="col">Observed</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.channel_id}>
              <th scope="row">{r.channel_name ?? r.channel_id}</th>
              <td className="c1-num">{int(r.subscribers)}</td>
              <td className="c1-num">{int(r.total_views)}</td>
              <td className="c1-num">{int(r.video_count)}</td>
              <td className="c1-num">{num(r.views_per_subscriber, 2)}</td>
              <td className="c1-num"><Change value={r.views_change} since={r.previous_observed_at} /></td>
              <td className="c1-num"><Change value={r.subscribers_change} since={r.previous_observed_at} /></td>
              <td>
                <TrendLine values={r.trend.map((p) => p.views)} label={`${r.channel_name ?? r.channel_id}: total views per day, last 60 days`} />
              </td>
              <td className="c1-nowrap">{r.observed_at ? colomboTime(r.observed_at) : DASH}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

function PortfolioBody({ data }: { data: ChannelsResponse }) {
  if (!data.configured) return <NotConfigured message={data.message} />;
  const asOf = <AsOfLabel asOf={data.as_of} source={data.source} />;
  const observed = data.channels.some((c) => c.observed_at !== null);
  return (
    <>
      {asOf}
      <Card title="Derana channels" actions={asOf}
        info="Latest public channel statistics from the nightly collection, with the change since each channel's previous snapshot.">
        {data.channels.length === 0 || !observed ? <NoSnapshots what="channel snapshots" /> : <ChannelTable rows={data.channels} />}
      </Card>
      <Notice>
        <strong>Reading these numbers.</strong> Values are public YouTube Data API statistics, not model output.
        YouTube rounds public subscriber counts, so subscriber changes often show 0 or jump in steps; hidden counts
        appear as {DASH}. A change is measured against the channel's previous snapshot, whose date is shown, which is not
        always the day before. Views per subscriber is lifetime views divided by current subscribers, a descriptive
        ratio rather than a growth label. Each trend line is scaled to its own channel and shows shape only.
      </Notice>
    </>
  );
}

export function ChannelPortfolioPage() {
  const state = useApi((signal) => getChannels(signal), []);
  return (
    <div className="c1-page">
      <PageHeader eyebrow={C1_EYEBROW} title="Channel Portfolio"
        description="The owned Derana channels in the Component 1 study, with their latest collected statistics." />
      {(state.status === "idle" || state.status === "loading") && <Loading variant="table" rows={8} label="Loading channel portfolio…" />}
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="Component 1 channel portfolio" />}
      {state.status === "success" && <PortfolioBody data={state.data} />}
    </div>
  );
}
