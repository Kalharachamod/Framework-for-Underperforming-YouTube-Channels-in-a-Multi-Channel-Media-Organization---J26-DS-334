import { useState } from "react";
import { EmptyState, ErrorState, Loading } from "../../../components/common/States";
import { Badge, Card, Select, TableWrap } from "../../../components/common/ui";
import { useApi } from "../../../hooks/useApi";
import { int, pct } from "../../../utils/format";
import { getOpportunities, type OpportunitiesResponse, type Opportunity, type PlanChannel } from "../api";
import { DAYS, hourText, lengthText, ReasonList } from "./ReasonList";
import { ConfidenceBadge } from "./Verdict";

function OpportunityTable({ rows, label }: { rows: Opportunity[]; label: string }) {
  return (
    <TableWrap label={label}>
      <table className="table table--compact">
        <thead>
          <tr>
            <th scope="col">Length</th>
            <th scope="col">Best day and hour</th>
            <th scope="col">Category</th>
            <th scope="col" className="c1-num">Chance</th>
            <th scope="col">Confidence</th>
            <th scope="col">Why</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((o) => (
            <tr key={`${o.duration_seconds} ${o.publish_hour} ${o.category_id}`}>
              <th scope="row" className="c1-nowrap">{lengthText(o.duration_seconds)}</th>
              <td className="c1-nowrap">{DAYS[o.publish_weekday]}<span className="c1-change__since">{hourText(o.publish_hour)}</span></td>
              <td>{o.category}</td>
              <td className="c1-num">{pct(o.probability)}</td>
              <td><ConfidenceBadge level={o.confidence} /></td>
              <td className="c1-reason-cell">
                <ReasonList reasons={o.reasons} />
                {o.warnings.length > 0 && <ul className="c1-reasons c1-unusual">{o.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

function Lists({ data }: { data: OpportunitiesResponse }) {
  return (
    <>
      <h3 className="c1-group">Inside the channel's usual practice</h3>
      {data.inside.length > 0 ? <OpportunityTable rows={data.inside} label="Opportunities inside usual practice" />
        : <EmptyState title="No opportunity inside usual practice">
            <p>None of the plans like this channel's past videos is predicted above its usual views.</p>
          </EmptyState>}
      {data.outside.length > 0 && (
        <>
          <h3 className="c1-group"><Badge tone="warn">Outside usual practice</Badge></h3>
          <p className="muted">The channel has rarely or never made videos like these, so the estimates are less reliable.</p>
          <OpportunityTable rows={data.outside} label="Opportunities outside usual practice" />
        </>
      )}
      <p className="muted c1-note">Best of {int(data.plans_scored)} made-up videos: 45 s, 3 min, 10 min, 22 min 30 s or 45 min long, at every
        hour and weekday, in the channel's own categories, with its typical time between uploads. Only plans predicted above the usual
        views are listed, once per length, hour and category. These are patterns in past videos, not proof that a longer or later
        video would bring more views. The model knows the category of a video, but not its title or subject.</p>
    </>
  );
}

function ChannelOpportunities({ channelId }: { channelId: string }) {
  const state = useApi((signal) => getOpportunities(channelId, signal), [channelId]);
  if (state.status === "error") return <ErrorState error={state.error} onRetry={state.reload} what="Opportunities" />;
  return state.status === "success" ? <Lists data={state.data} /> : <Loading variant="table" rows={5} label="Loading opportunities…" />;
}

export function Opportunities({ channels }: { channels: PlanChannel[] }) {
  const [channelId, setChannelId] = useState(channels[0]?.channel_id ?? "");
  return (
    <Card title="Top opportunities" info="Planned videos with the highest estimated chance of beating the channel's usual views after 7 days.">
      <Select id="c1-best-channel" label="Channel for opportunities" value={channelId} onChange={setChannelId}
        options={channels.map((c) => ({ value: c.channel_id, label: c.channel_name }))} />
      {channelId && <ChannelOpportunities key={channelId} channelId={channelId} />}
    </Card>
  );
}
