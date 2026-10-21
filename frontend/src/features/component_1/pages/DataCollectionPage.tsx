import { Badge, Card, PageHeader, StatCard, StatGrid, TableWrap, type Tone } from "../../../components/common/ui";
import { ErrorState, Loading } from "../../../components/common/States";
import { useApi } from "../../../hooks/useApi";
import { int } from "../../../utils/format";
import { getCollection, type CollectionResponse } from "../api";
import { AsOfLabel, colomboTime } from "../components/AsOfLabel";
import { C1_EYEBROW, NoSnapshots, NotConfigured } from "../components/C1States";

const STATUS_TONE: Record<string, Tone> = { complete: "ok", partial: "warn", failed: "bad", running: "neutral", pending: "neutral" };

function RunStatus({ status }: { status: string }) {
  return <Badge tone={STATUS_TONE[status] ?? "neutral"}>{status}</Badge>;
}

function CollectionBody({ data }: { data: CollectionResponse }) {
  if (!data.configured) return <NotConfigured message={data.message} />;
  const asOf = <AsOfLabel asOf={data.as_of} source={data.source} />;
  const run = data.last_run;
  return (
    <>
      {asOf}
      <StatGrid label="Collection summary">
        <StatCard
          label="Last nightly run"
          value={run ? <RunStatus status={run.status} /> : "No run yet"}
          hint={run ? `Started ${colomboTime(run.started_at)} · ${run.ended_at ? `ended ${colomboTime(run.ended_at)}` : "not finished"}` : undefined}
        />
        <StatCard label="Next scheduled run" value={data.schedule.label} hint={`Next: ${colomboTime(data.schedule.next_run_at)} Asia/Colombo (planned)`} />
        <StatCard label="Derana channels tracked" value={int(data.totals?.owned_channels)} hint="Owned channels in the approved study cohort" />
        <StatCard label="Derana videos tracked" value={int(data.totals?.owned_videos_tracked)} hint="Videos admitted by the collector, not each channel's full catalogue" />
      </StatGrid>

      <Card title="Snapshots per collection day" actions={asOf}
        info="One row per nightly run in the last 60 days. Counts cover Derana channels and their tracked videos only.">
        {data.days.length === 0 ? (
          <NoSnapshots what="collection runs" />
        ) : (
          <TableWrap label="Snapshots per collection day">
            <table className="table table--compact">
              <thead>
                <tr>
                  <th scope="col">Collection day</th>
                  <th scope="col">Run status</th>
                  <th scope="col" className="c1-num">Channel snapshots</th>
                  <th scope="col" className="c1-num">Video snapshots</th>
                </tr>
              </thead>
              <tbody>
                {data.days.map((d) => (
                  <tr key={`${d.collection_date}-${d.status}-${d.channel_snapshots}-${d.video_snapshots}`}>
                    <td>{d.collection_date}</td>
                    <td><RunStatus status={d.status} /></td>
                    <td className="c1-num">{int(d.channel_snapshots)}</td>
                    <td className="c1-num">{int(d.video_snapshots)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Card>
    </>
  );
}

export function DataCollectionPage() {
  const state = useApi((signal) => getCollection(signal), []);
  return (
    <div className="c1-page">
      <PageHeader eyebrow={C1_EYEBROW} title="Data Collection"
        description="Nightly YouTube Data API snapshots of the Derana channels studied in Component 1. Times are shown in Asia/Colombo." />
      {(state.status === "idle" || state.status === "loading") && <Loading variant="cards" rows={4} label="Loading collection status…" />}
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="Component 1 collection status" />}
      {state.status === "success" && <CollectionBody data={state.data} />}
    </div>
  );
}
