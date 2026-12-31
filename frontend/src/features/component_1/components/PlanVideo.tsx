import { type ReactNode, useState } from "react";
import { EmptyState, ErrorState, Loading } from "../../../components/common/States";
import { Badge, Card, Select } from "../../../components/common/ui";
import { useApi } from "../../../hooks/useApi";
import { int, pct } from "../../../utils/format";
import {
  getPeers, getPlan, type PeerChannel, type PeersResponse, type PlanChannel, type PlanImprovement, type PlanOptions, type PlanQuery,
  type PlanResponse, postPlanRun5, type Run5PlanQuery, type Run5PlanResponse, type TrackRecord,
} from "../api";
import { PeerPlanSuggestions, peersAgree } from "./PeerPlan";
import { DAYS, hourText, ReasonList } from "./ReasonList";
import { ClassBadge, ConfidenceBadge } from "./Verdict";

const HOURS = Array.from({ length: 24 }, (_, h) => ({ value: String(h), label: hourText(h) }));
const MAX_SECONDS = 43_200;
const MAX_GAP_DAYS = 365;
const MAX_TITLE = 100;
const MAX_DESCRIPTION = 5000;
const MAX_TAGS = 500;
export const RUN5_LABEL = "Run 5 (added experiment, text-style features); confidence checked for run 4 only";
export const RUN5_WARNING = "Read with care: run 5 was tested on a reused test week, and on the holdout the text-style "
  + "features did not meet their rule.";

function NumberField({ id, label, value, onChange, max, step = 1, hint, describedBy }: {
  id: string; label: string; value: string; onChange: (v: string) => void; max: number; step?: number | "any"; hint?: string;
  /** The id of a hint shown elsewhere (the shared hint of the text fields). */
  describedBy?: string;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} type="number" min={0} max={max} step={step} value={value} aria-describedby={hint ? `${id}-hint` : describedBy}
        onChange={(e) => onChange(e.target.value)} />
      {hint && <span className="c1-hint" id={`${id}-hint`}>{hint}</span>}
    </div>
  );
}

function TrackRecordLine({ record, label = "Track record" }: { record: TrackRecord; label?: string }) {
  return (
    <p className="muted">{label}: of the {int(record.videos)} test videos with an estimate of {pct(record.low)} to {pct(record.high)},{" "}
      {int(record.above_baseline)} ({pct(record.above_baseline / record.videos)}) really were above their channel's baseline.</p>
  );
}

function Estimate({ plan, run5, peers }: { plan: PlanResponse; run5?: ReactNode; peers?: ReactNode }) {
  const { track_record: record } = plan;
  const choices = plan.reasons.filter((r) => r.kind === "choice");
  const history = plan.reasons.filter((r) => r.kind === "history");
  return (
    <div className="c1-estimate" role="status">
      <p><strong className="c1-estimate__value">{pct(plan.probability)}</strong> estimated chance of more
        than {int(plan.views_to_beat)} views after 7 days, the channel's usual level.</p>
      <p><ClassBadge above={plan.predicted_above} /> Confidence: <ConfidenceBadge level={plan.confidence} /></p>
      {record.videos > 0 && <TrackRecordLine record={record} />}
      {plan.warnings.length > 0 && (
        <div>
          <Badge tone="warn">Less reliable for this plan</Badge>
          <ul className="c1-reasons">{plan.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      )}
      {peers}
      <div className="c1-columns">
        {choices.length > 0 && <div><h3>Your choices</h3><ReasonList reasons={choices} /></div>}
        {history.length > 0 && <div><h3>The channel's history</h3><ReasonList reasons={history} /></div>}
      </div>
      {run5}
    </div>
  );
}

/** The run 5 estimate under the run 4 one, in the same box: an added experiment with its own threshold. */
function Run5Line({ data }: { data: Run5PlanResponse }) {
  const record = data.track_record;
  return (
    <>
      <p><strong className="c1-estimate__value">{pct(data.probability)}</strong> estimated chance by run 5.{" "}
        <ClassBadge above={data.predicted_above} /> <span className="muted">(run 5 threshold {pct(data.threshold)})</span></p>
      {data.reasons.length > 0 && (
        <ul className="c1-reasons" aria-label="Run 5 text reasons">
          {data.reasons.map((r) => (
            <li key={r.reason}>
              <span className={r.push > 0 ? "c1-change--up" : "c1-change--down"} aria-hidden="true">{r.push > 0 ? "▲" : "▼"}</span> {r.text}
              {r.typical && <>{" "}<Badge tone="neutral">Typical value</Badge></>}
            </li>
          ))}
        </ul>
      )}
      {record.videos > 0 && <TrackRecordLine record={record} label="Track record (run 5)" />}
      <p className="muted c1-note">{data.track_record_note}</p>
    </>
  );
}

function Run5Estimate({ query }: { query: Run5PlanQuery }) {
  const state = useApi((signal) => postPlanRun5(query, signal), [query]);
  // Nothing until the answer is known, and nothing extra if run 5 is not exported.
  if (state.status === "idle" || state.status === "loading" || (state.status === "error" && state.error.code === "not_found")) return null;
  return (
    <section className="c1-run5-plan" aria-label="Run 5 estimate">
      <h3>{RUN5_LABEL}</h3>
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="The run 5 estimate" />}
      {state.status === "success" && <Run5Line data={state.data} />}
      <p className="c1-run5-plan__warning"><strong>{RUN5_WARNING}</strong></p>
    </section>
  );
}

export const WHAT_IF_NOTE = "These are the model's what-if suggestions, not a guarantee. Probabilities above 60% tend to be optimistic.";

function points(gain: number): string {
  const n = Math.round(gain * 100);
  return `${n < 0 ? "−" : "+"}${Math.abs(n)} points`;
}

/** Up to 3 changes inside the channel's usual range that bring the plan to its usual level (the rules of Refinement 1).
 * For a plan above that level but outside the usual range, plans inside it that also reach it (a dashboard addition).
 * `peer`: the channel in peers.json, if exported; a change whose value is "Works for both" there gets "Peers agree"
 * (display only: the suggestions and their order are unchanged). */
export function Improvement({ data, peer }: { data: PlanImprovement; peer?: PeerChannel }) {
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
                  {s.changes.map((c) => (
                    <li key={c.feature}><strong>{c.label}:</strong> {c.old} → {c.new}
                      {peersAgree(peer, c, s) && <>{" "}<Badge tone="ok">Peers agree</Badge></>}</li>
                  ))}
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

/** The form starts at the channel's typical video. Any change clears the shown estimate, so it always fits the form.
 * The title, description and number of tags are optional: when one is filled, the run 5 estimate is asked too. They
 * live only in this component's state and the POST body (never in storage or the URL), and the form is mounted anew
 * for each channel, so a channel change clears them. */
function PlanForm({ channel, peers, peer }: { channel: PlanChannel; peers: PeersResponse | null; peer?: PeerChannel }) {
  const typicalGap = String(Number((channel.typical_gap_days * 24).toFixed(2)));
  const [minutes, setMinutes] = useState(String(Math.floor(channel.typical_length / 60)));
  const [seconds, setSeconds] = useState(String(channel.typical_length % 60));
  const [category, setCategory] = useState(channel.categories[0]?.category_id ?? "");
  const [weekday, setWeekday] = useState("0");
  const [hour, setHour] = useState(String(channel.typical_hour));
  const [gap, setGap] = useState(typicalGap);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tags, setTags] = useState("");
  const [asked, setAsked] = useState<PlanQuery | null>(null);
  const [askedRun5, setAskedRun5] = useState<Run5PlanQuery | null>(null);
  const state = useApi((signal) => getPlan(asked as PlanQuery, signal), [asked], asked !== null);

  const change = (set: (v: string) => void) => (v: string) => { set(v); setAsked(null); setAskedRun5(null); };
  const length = Number(minutes) * 60 + Number(seconds);
  const days = gap === "" ? NaN : Number(gap) / 24;
  const tagCount = Number(tags);
  const tagsValid = tags === "" || (Number.isInteger(tagCount) && tagCount >= 0 && tagCount <= MAX_TAGS);
  const textFilled = title.trim() !== "" || description.trim() !== "" || tags !== "";
  const valid = Number.isInteger(length) && length >= 1 && length <= MAX_SECONDS && days >= 0 && days <= MAX_GAP_DAYS && tagsValid;

  return (
    <>
      <form className="c1-form" aria-label="Plan a video" onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        const query: PlanQuery = {
          channel_id: channel.channel_id, duration_seconds: length, category_id: category,
          publish_weekday: Number(weekday), publish_hour: Number(hour),
          ...(gap === typicalGap ? {} : { days_since_previous_upload: days }),
        };
        setAsked(query);
        setAskedRun5(textFilled ? { ...query, title, description, ...(tags === "" ? {} : { tag_count: tagCount }) } : null);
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
        <fieldset className="c1-form__text">
          <legend>Text of the video (optional)</legend>
          <div className="field">
            <label htmlFor="c1-plan-title">Title</label>
            <input id="c1-plan-title" type="text" maxLength={MAX_TITLE} autoComplete="off" spellCheck={false} value={title}
              aria-describedby="c1-plan-text-hint" onChange={(e) => change(setTitle)(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="c1-plan-description">Description</label>
            <textarea id="c1-plan-description" rows={3} maxLength={MAX_DESCRIPTION} autoComplete="off" spellCheck={false}
              value={description} aria-describedby="c1-plan-text-hint" onChange={(e) => change(setDescription)(e.target.value)} />
          </div>
          <NumberField id="c1-plan-tags" label="Number of tags" value={tags} onChange={change(setTags)} max={MAX_TAGS}
            describedBy="c1-plan-text-hint" />
          <span className="c1-hint" id="c1-plan-text-hint">Optional. A blank field uses this channel's typical value.</span>
        </fieldset>
        <button type="submit" className="button button--primary" disabled={!valid}>Estimate</button>
      </form>
      {!valid && <p className="c1-hint" role="alert">Enter a length from 1 second to 12 hours, a gap from 0 hours to 365 days
        and, if you like, a whole number of tags from 0 to 500.</p>}
      {state.status === "loading" && <Loading label="Estimating…" />}
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="The estimate" />}
      {state.status === "success" && asked && (
        <>
          <Estimate plan={state.data} run5={askedRun5 && <Run5Estimate query={askedRun5} />}
            peers={peers && peer && <PeerPlanSuggestions peers={peers} channel={peer} facts={{
              duration_seconds: asked.duration_seconds, publish_hour: asked.publish_hour, publish_weekday: asked.publish_weekday,
              days_since_previous_upload: state.data.days_since_previous_upload, title, description, tags,
            }} />} />
          <Improvement data={state.data.improvement} peer={peer} />
        </>
      )}
    </>
  );
}

export function PlanVideo({ options }: { options: PlanOptions }) {
  const [channelId, setChannelId] = useState(options.channels[0]?.channel_id ?? "");
  const channel = options.channels.find((c) => c.channel_id === channelId);
  // The peer comparison, if exported; without it (or if it cannot be read) nothing extra is shown.
  const peerState = useApi((signal) => getPeers(signal), []);
  const peers = peerState.status === "success" ? peerState.data : null;
  const peer = peers?.channels.find((c) => c.channel_name === channel?.channel_name);
  return (
    <Card title="Plan a video" info="Scores a made-up video with the saved model of the chosen channel, in the channel's state at the data freeze.">
      {!options.available || !channel ? (
        <EmptyState title="Plan a video is not available on this server">{options.message && <p>{options.message}</p>}</EmptyState>
      ) : (
        <>
          <Select id="c1-plan-channel" label="Channel" value={channelId} onChange={setChannelId}
            options={options.channels.map((c) => ({ value: c.channel_id, label: c.channel_name }))} />
          <PlanForm key={channelId} channel={channel} peers={peers} peer={peer} />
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
