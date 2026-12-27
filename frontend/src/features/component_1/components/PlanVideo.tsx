import { useState } from "react";
import { EmptyState, ErrorState, Loading } from "../../../components/common/States";
import { Badge, Card, Select } from "../../../components/common/ui";
import { useApi } from "../../../hooks/useApi";
import { int, pct } from "../../../utils/format";
import { getPlan, type PlanChannel, type PlanImprovement, type PlanOptions, type PlanQuery, type PlanResponse } from "../api";
import { DAYS, hourText, ReasonList } from "./ReasonList";
import { ClassBadge, ConfidenceBadge } from "./Verdict";

const HOURS = Array.from({ length: 24 }, (_, h) => ({ value: String(h), label: hourText(h) }));
const MAX_SECONDS = 43_200;
const MAX_GAP_DAYS = 365;

function NumberField({ id, label, value, onChange, max, step = 1, hint }: {
  id: string; label: string; value: string; onChange: (v: string) => void; max: number; step?: number | "any"; hint?: string;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} type="number" min={0} max={max} step={step} value={value} aria-describedby={hint ? `${id}-hint` : undefined}
        onChange={(e) => onChange(e.target.value)} />
      {hint && <span className="c1-hint" id={`${id}-hint`}>{hint}</span>}
    </div>
  );
}

function Estimate({ plan }: { plan: PlanResponse }) {
  const { track_record: record } = plan;
  const choices = plan.reasons.filter((r) => r.kind === "choice");
  const history = plan.reasons.filter((r) => r.kind === "history");
  return (
    <div className="c1-estimate" role="status">
      <p><strong className="c1-estimate__value">{pct(plan.probability)}</strong> estimated chance of more
        than {int(plan.views_to_beat)} views after 7 days, the channel's usual level.</p>
      <p><ClassBadge above={plan.predicted_above} /> Confidence: <ConfidenceBadge level={plan.confidence} /></p>
      {record.videos > 0 && (
        <p className="muted">Track record: of the {int(record.videos)} test videos with an estimate of {pct(record.low)} to {pct(record.high)},{" "}
          {int(record.above_baseline)} ({pct(record.above_baseline / record.videos)}) really were above their channel's baseline.</p>
      )}
      {plan.warnings.length > 0 && (
        <div>
          <Badge tone="warn">Less reliable for this plan</Badge>
          <ul className="c1-reasons">{plan.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      )}
      <div className="c1-columns">
        {choices.length > 0 && <div><h3>Your choices</h3><ReasonList reasons={choices} /></div>}
        {history.length > 0 && <div><h3>The channel's history</h3><ReasonList reasons={history} /></div>}
      </div>
    </div>
  );
}

export const WHAT_IF_NOTE = "These are the model's what-if suggestions, not a guarantee. Probabilities above 60% tend to be optimistic.";

function points(gain: number): string {
  const n = Math.round(gain * 100);
  return `${n < 0 ? "−" : "+"}${Math.abs(n)} points`;
}

/** Up to 3 changes inside the channel's usual range that bring the plan to its usual level (the rules of Refinement 1).
 * For a plan above that level but outside the usual range, plans inside it that also reach it (a dashboard addition). */
export function Improvement({ data }: { data: PlanImprovement }) {
  return (
    <section className="c1-improve" aria-label="How to improve this plan">
      <h3>How to improve this plan</h3>
      {data.status === "suggestions" || data.status === "outside_suggestions" ? (
        <>
          <p className="muted">{data.message}</p>
          <ol className="c1-improve__list">
            {data.suggestions.map((s) => (
              <li key={s.changes.map((c) => `${c.feature} ${c.new}`).join(" ")}>
                <ul className="c1-reasons">
                  {s.changes.map((c) => <li key={c.feature}><strong>{c.label}:</strong> {c.old} → {c.new}</li>)}
                </ul>
                <p>New estimate <strong>{pct(s.probability)}</strong> <span className="muted">({points(s.gain)})</span>.
                  Confidence: <ConfidenceBadge level={s.confidence} /></p>
              </li>
            ))}
          </ol>
        </>
      ) : (
        <p>{data.message}{(data.status === "none_reach" || data.status === "outside_none_reach") && data.best_probability !== null
          && ` The best reachable estimate is ${pct(data.best_probability)}.`}</p>
      )}
      <p className="muted c1-note">{WHAT_IF_NOTE}</p>
    </section>
  );
}

/** The form starts at the channel's typical video. Any change clears the shown estimate, so it always fits the form. */
function PlanForm({ channel }: { channel: PlanChannel }) {
  const typicalGap = String(Number((channel.typical_gap_days * 24).toFixed(2)));
  const [minutes, setMinutes] = useState(String(Math.floor(channel.typical_length / 60)));
  const [seconds, setSeconds] = useState(String(channel.typical_length % 60));
  const [category, setCategory] = useState(channel.categories[0]?.category_id ?? "");
  const [weekday, setWeekday] = useState("0");
  const [hour, setHour] = useState(String(channel.typical_hour));
  const [gap, setGap] = useState(typicalGap);
  const [asked, setAsked] = useState<PlanQuery | null>(null);
  const state = useApi((signal) => getPlan(asked as PlanQuery, signal), [asked], asked !== null);

  const change = (set: (v: string) => void) => (v: string) => { set(v); setAsked(null); };
  const length = Number(minutes) * 60 + Number(seconds);
  const days = gap === "" ? NaN : Number(gap) / 24;
  const valid = Number.isInteger(length) && length >= 1 && length <= MAX_SECONDS && days >= 0 && days <= MAX_GAP_DAYS;

  return (
    <>
      <form className="c1-form" aria-label="Plan a video" onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        setAsked({
          channel_id: channel.channel_id, duration_seconds: length, category_id: category,
          publish_weekday: Number(weekday), publish_hour: Number(hour),
          ...(gap === typicalGap ? {} : { days_since_previous_upload: days }),
        });
      }}>
        <NumberField id="c1-plan-minutes" label="Length: minutes" value={minutes} onChange={change(setMinutes)} max={720} />
        <NumberField id="c1-plan-seconds" label="Length: seconds" value={seconds} onChange={change(setSeconds)} max={59} />
        <Select id="c1-plan-weekday" label="Publish weekday" value={weekday} onChange={change(setWeekday)}
          options={DAYS.map((d, i) => ({ value: String(i), label: d }))} />
        <Select id="c1-plan-hour" label="Publish hour (Colombo)" value={hour} onChange={change(setHour)} options={HOURS} />
        <NumberField id="c1-plan-gap" label="Hours since previous upload (optional)" value={gap} onChange={change(setGap)} max={MAX_GAP_DAYS * 24} step="any"
          hint={`Filled in with this channel's typical gap (${typicalGap} h).`} />
        <div>
          <Select id="c1-plan-category" label="Category" value={category} onChange={change(setCategory)}
            options={channel.categories.map((c) => ({ value: c.category_id, label: c.name }))} />
          <span className="c1-hint">Only categories this channel has used. Category barely affects the result.</span>
        </div>
        <button type="submit" className="button button--primary" disabled={!valid}>Estimate</button>
      </form>
      {!valid && <p className="c1-hint" role="alert">Enter a length from 1 second to 12 hours and a gap from 0 hours to 365 days.</p>}
      {state.status === "loading" && <Loading label="Estimating…" />}
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="The estimate" />}
      {state.status === "success" && (
        <>
          <Estimate plan={state.data} />
          <Improvement data={state.data.improvement} />
        </>
      )}
    </>
  );
}

export function PlanVideo({ options }: { options: PlanOptions }) {
  const [channelId, setChannelId] = useState(options.channels[0]?.channel_id ?? "");
  const channel = options.channels.find((c) => c.channel_id === channelId);
  return (
    <Card title="Plan a video" info="Scores a made-up video with the saved model of the chosen channel, in the channel's state at the data freeze.">
      {!options.available || !channel ? (
        <EmptyState title="Plan a video is not available on this server">{options.message && <p>{options.message}</p>}</EmptyState>
      ) : (
        <>
          <Select id="c1-plan-channel" label="Channel" value={channelId} onChange={setChannelId}
            options={options.channels.map((c) => ({ value: c.channel_id, label: c.channel_name }))} />
          <PlanForm key={channelId} channel={channel} />
          <p className="muted c1-note">The estimate describes patterns in past videos. It does not prove that changing the length or
            the hour would bring more views.</p>
          {options.not_enough_history.length > 0 && (
            <p className="muted c1-note">Not enough history for an estimate (fewer than 20 training videos):{" "}
              {options.not_enough_history.map((c) => `${c.channel_name} (${c.training_videos})`).join(", ")}.</p>
          )}
        </>
      )}
    </Card>
  );
}
