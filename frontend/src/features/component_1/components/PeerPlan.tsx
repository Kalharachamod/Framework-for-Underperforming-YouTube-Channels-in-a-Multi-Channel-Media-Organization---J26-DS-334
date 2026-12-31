import { Link } from "react-router-dom";
import { Badge } from "../../../components/common/ui";
import type { PeerChannel, PeerNote, PeerSuggestion, PeersResponse, PlanChange, PlanSuggestion } from "../api";
import { blank, descriptionFeatures, titleFeatures } from "../textStyle";
import { DAYS, hourText, lengthText } from "./ReasonList";

/** The peer comparison beside "Plan a video": display only. Nothing here changes an estimate, the threshold or "How to
 * improve this plan"; it reads peers.json as exported and compares the plan's own values with its suggestions. */

/** The plan as asked: its choices, the gap the estimate used (days) and the text fields as typed (never sent here). */
export interface PlanFacts {
  duration_seconds: number;
  publish_hour: number;
  publish_weekday: number;
  days_since_previous_upload: number;
  title: string;
  description: string;
  /** As typed; "" when left blank. */
  tags: string;
}

const QUINTILE = new Set(["title_chars", "description_chars", "description_lines", "tag_count"]);
const SHARES = new Set(["title_sinhala_share", "title_latin_share", "title_upper_share_latin"]);
const EXPLORATORY = "Exploratory, not pre-registered:";
const FIELD_WORDS = { title: "title", description: "description", tags: "number of tags" } as const;
// The practices of "How to improve this plan" and the plan values they change.
const CHANGED: Record<PlanChange["feature"], keyof Pick<PlanSuggestion, "duration_seconds" | "publish_hour" | "publish_weekday" | "days_since_previous_upload">> = {
  length: "duration_seconds", hour: "publish_hour", weekday: "publish_weekday", gap: "days_since_previous_upload",
};

/** "20 min", "6.5 hours", "3.0 days": as gap_text() of the backend. */
function gapText(days: number): string {
  if (days * 24 < 1) return `${(days * 24 * 60).toFixed(0)} min`;
  return days < 2 ? `${(days * 24).toFixed(1)} hours` : `${days.toFixed(1)} days`;
}

/** One value of a practice in words, as practice_value_text() of the export. */
export function practiceValueText(practice: string, value: number): string {
  if (practice === "length") return lengthText(Math.trunc(value));
  if (practice === "hour") return hourText(value);
  if (practice === "weekday") return DAYS[value];
  if (practice === "gap") return gapText(value);
  if (SHARES.has(practice)) return `${(value * 100).toFixed(0)}%`;
  return Number.isInteger(value) ? value.toLocaleString("en-US")
    : value.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

type Own = { kind: "value"; value: number } | { kind: "typical"; field: keyof typeof FIELD_WORDS };

/** The plan's own value of a practice. A blank text field took the channel's typical value. */
export function planValue(practice: string, facts: PlanFacts): Own {
  if (practice === "length") return { kind: "value", value: facts.duration_seconds };
  if (practice === "hour") return { kind: "value", value: facts.publish_hour };
  if (practice === "weekday") return { kind: "value", value: facts.publish_weekday };
  if (practice === "gap") return { kind: "value", value: facts.days_since_previous_upload };
  if (practice === "tag_count") return facts.tags === "" ? { kind: "typical", field: "tags" } : { kind: "value", value: Number(facts.tags) };
  if (practice.startsWith("title_")) {
    return blank(facts.title) ? { kind: "typical", field: "title" }
      : { kind: "value", value: titleFeatures(facts.title)[practice as keyof ReturnType<typeof titleFeatures>] };
  }
  return blank(facts.description) ? { kind: "typical", field: "description" }
    : { kind: "value", value: descriptionFeatures(facts.description)[practice as keyof ReturnType<typeof descriptionFeatures>] };
}

/** The comparison's bin of a value, as Practice.bin_of() of peer_comparison.py: the quintile practices by their edges,
 * the others by the nearest compared value (clipped to their range; the first on a tie). Null when unknown. */
export function binOf(channel: PeerChannel, practice: string, value: number): number | null {
  if (Number.isNaN(value)) return null;
  if (QUINTILE.has(practice)) {
    const edges = channel.quintile_edges?.[practice as keyof NonNullable<PeerChannel["quintile_edges"]>];
    return edges ? edges.filter((e) => e <= value).length : null;
  }
  const values = channel.effects.filter((e) => e.practice === practice).map((e) => e.value);
  if (!values.length) return null;
  const clipped = Math.min(Math.max(value, Math.min(...values)), Math.max(...values));
  return values.reduce((best, v, i) => (Math.abs(v - clipped) < Math.abs(values[best] - clipped) ? i : best), 0);
}

export type Comparison =
  | { kind: "already" }
  | { kind: "consider"; own: string }
  | { kind: "typical"; field: keyof typeof FIELD_WORDS }
  | { kind: "nothing_to_count" }
  | { kind: "no_bins"; own: string };

/** "Your plan already does this" when the plan's value is in the suggested bin, otherwise its value. */
export function comparePlan(channel: PeerChannel, suggestion: PeerSuggestion, facts: PlanFacts): Comparison {
  const own = planValue(suggestion.practice, facts);
  if (own.kind === "typical") return own;
  if (Number.isNaN(own.value)) return { kind: "nothing_to_count" };
  const mine = binOf(channel, suggestion.practice, own.value);
  const suggested = binOf(channel, suggestion.practice, suggestion.value);
  const text = practiceValueText(suggestion.practice, own.value);
  if (mine === null || suggested === null) return { kind: "no_bins", own: text };
  return mine === suggested ? { kind: "already" } : { kind: "consider", own: text };
}

/** True when the change's practice and new value are "Works for both" in peers.json (the same Refinement 1 grid). */
export function peersAgree(channel: PeerChannel | undefined, change: PlanChange, suggestion: PlanSuggestion): boolean {
  if (!channel || channel.status !== "compared") return false;
  const value = suggestion[CHANGED[change.feature]];
  return channel.effects.some((e) => e.practice === change.feature && e.verdict === "Works for both"
    && Math.abs(e.value - value) <= 1e-6 * Math.max(1, Math.abs(value)));
}

function YourPlan({ comparison, suggestion }: { comparison: Comparison; suggestion: PeerSuggestion }) {
  const consider = suggestion.value_text;
  switch (comparison.kind) {
    case "already":
      return <p><Badge tone="ok">Your plan already does this</Badge></p>;
    case "consider":
      return <p>Your plan: {comparison.own}, consider {consider}.</p>;
    case "typical":
      return <p>Your plan: the {FIELD_WORDS[comparison.field]} was left blank, so the channel's typical value was used (about{" "}
        {suggestion.typical_text}); consider {consider}.</p>;
    case "nothing_to_count":
      return <p>Your plan: the title has no {suggestion.practice === "title_upper_share_latin" ? "Latin " : ""}letters to count;
        consider {consider}.</p>;
    default:
      return <p>Your plan: {comparison.own} (suggested: {consider}).</p>;
  }
}

function Note({ note }: { note: PeerNote }) {
  const rest = note.text.startsWith(EXPLORATORY) ? note.text.slice(EXPLORATORY.length) : note.text;
  return <p className="muted c1-note"><em>{EXPLORATORY}</em>{rest}</p>;
}

/** "Suggestions from similar channels", inside the estimate box. Nothing for a channel the comparison did not cover. */
export function PeerPlanSuggestions({ peers, channel, facts }: { peers: PeersResponse; channel: PeerChannel; facts: PlanFacts }) {
  const title = "Suggestions from similar channels";
  if (channel.status !== "compared") {
    return (
      <section className="c1-peer-plan" aria-label={title}>
        <p className="muted">{title}: {channel.status === "no_similar_peer"
          ? "none, as no similar channel was found for this channel."
          : `none, as the evidence from similar channels is weak for this channel${channel.check.reason ? ` (${channel.check.reason})` : ""}.`}</p>
      </section>
    );
  }
  const matched = channel.candidates.filter((c) => c.matched).map((c) => c.peer);
  return (
    <section className="c1-peer-plan" aria-label={title}>
      <h3>{title}</h3>
      <p className="muted">Matched peers: {matched.join(", ")}.</p>
      {channel.suggestions.length === 0 ? <p>No practice works for both this channel and its similar channels.</p> : (
        <ol className="c1-peer-plan__list">
          {channel.suggestions.map((s) => (
            <li key={s.rank}>
              <p><Badge tone="ok">{s.verdict}</Badge> <strong>{s.text}</strong></p>
              <YourPlan comparison={comparePlan(channel, s, facts)} suggestion={s} />
              {s.note && <Note note={s.note} />}
            </li>
          ))}
        </ol>
      )}
      <p className="muted c1-note">{peers.notes.causal} <Link to="/c1/peers">Peer comparison</Link></p>
    </section>
  );
}
