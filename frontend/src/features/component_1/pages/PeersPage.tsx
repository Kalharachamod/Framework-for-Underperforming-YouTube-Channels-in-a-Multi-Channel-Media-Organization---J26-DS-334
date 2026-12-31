import { useState } from "react";
import { ErrorState, Loading } from "../../../components/common/States";
import { Badge, Card, KeyValues, Notice, PageHeader, Select, StatCard, StatGrid, TableWrap } from "../../../components/common/ui";
import { useApi } from "../../../hooks/useApi";
import { DASH, int, num } from "../../../utils/format";
import { getPeers, type PeerChannel, type PeerNote, type PeersResponse } from "../api";
import { C1_EYEBROW } from "../components/C1States";

/** The peer comparison, as exported: per Derana channel (by name), its most similar public peer channels (named Peer
 * channel A, B, ... only), the peer model check, the classes of the compared practice values and up to 3 suggestions.
 * Correlational, not causal; the peer label differs from the Derana label, so effects are compared by direction only. */

/** A mean change in predicted chance, in percentage points. */
const pp = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v * 100).toFixed(1)} pp`;
const EXPLORATORY = "Exploratory, not pre-registered:";

function StatusBadge({ channel }: { channel: PeerChannel }) {
  if (channel.status === "compared") return <Badge tone="ok">Peer check passed</Badge>;
  if (channel.status === "weak") return <Badge tone="warn">Weak peer evidence</Badge>;
  return <Badge tone="neutral">No similar peer</Badge>;
}

function Intro({ data }: { data: PeersResponse }) {
  const { counts, settings } = data;
  return (
    <section className="c1-results-banner" aria-label="About this comparison">
      <p>Each Derana channel was matched with up to {settings.top_peers} similar public channels out of {counts.peers}, by channel
        profile (similarity at least {num(settings.min_similarity, 1)}). A model trained only on the matched peers'
        videos ({int(counts.labelled_peer_videos)} labelled peer videos in all) was set beside the channel's own run 5 model. A
        practice value counts as “Works for both” when it raises the predicted chance by more than {pp(settings.margin)} in both
        models. The plan was fixed in advance ({data.plan}) and the comparison ran once (commit {data.run_git_commit.slice(0, 7)}).</p>
    </section>
  );
}

function Notes({ data }: { data: PeersResponse }) {
  return (
    <aside className="notice c1-run5__warnings" aria-label="Peer comparison notes">
      {(["causal", "label", "text", "peers"] as const).map((k) => <p key={k}><strong>{data.notes[k]}</strong></p>)}
    </aside>
  );
}

function Headline({ data }: { data: PeersResponse }) {
  const { counts } = data;
  return (
    <StatGrid label="Peer comparison results">
      <StatCard label="Derana channels" value={int(counts.targets)} hint="Every channel with a run 5 model" />
      <StatCard label="With a similar peer" value={`${counts.matched} of ${counts.targets}`}
        hint={`${counts.targets - counts.matched} with no similar peer`} />
      <StatCard label="Peer channels" value={int(counts.peers)} hint="Public channels, named by letter only" />
      <StatCard label="Labelled peer videos" value={int(counts.labelled_peer_videos)} />
      <StatCard label="Suggestions" value={int(counts.suggestions)} hint={`At most ${data.settings.max_suggestions} per channel`} />
    </StatGrid>
  );
}

function Note({ note }: { note: PeerNote }) {
  const rest = note.text.startsWith(EXPLORATORY) ? note.text.slice(EXPLORATORY.length) : note.text;
  return <p className="c1-note"><em>{EXPLORATORY}</em>{rest}</p>;
}

function Peers({ channel, data }: { channel: PeerChannel; data: PeersResponse }) {
  const matched = channel.candidates.filter((c) => c.matched);
  const others = channel.candidates.filter((c) => !c.matched);
  const list = (rows: typeof others) => rows.map((c) => `${c.peer} (${num(c.similarity)})`).join(", ");
  return (
    <Card title="Matched peers"
      info="Similarity is the cosine of the channel profiles (subscribers, share of short videos, typical length, uploads per week and YouTube category shares), from 0 to 1. Peer channels are named by letter only.">
      {matched.length ? (
        <ul className="c1-peer-list" aria-label={`Peers matched with ${channel.channel_name}`}>
          {matched.map((c) => <li key={c.peer}><strong>{c.peer}</strong> <span className="muted">similarity {num(c.similarity)}</span></li>)}
        </ul>
      ) : (
        <p>No similar peer: none of the {data.counts.peers} peer channels reached a similarity of {num(data.settings.min_similarity, 1)}.</p>
      )}
      {others.length > 0 && (
        <p className="muted c1-note">{matched.length ? "Not matched (below" : "Closest candidates (all below"} {num(data.settings.min_similarity, 1)}):{" "}
          {list(others)}.</p>
      )}
    </Card>
  );
}

function Check({ channel, data }: { channel: PeerChannel; data: PeersResponse }) {
  const { check } = channel;
  return (
    <Card title="Peer model check">
      {channel.status === "no_similar_peer" ? (
        <p>Not run: this channel has no similar peer, so there is no peer model and no suggestion.</p>
      ) : (
        <>
          <p><StatusBadge channel={channel} /></p>
          <KeyValues rows={[
            ["ROC-AUC on the newest peer videos", num(check.roc_auc)],
            ["Newest peer videos scored", `${int(check.newest_videos)} (${int(check.newest_above)} above their peer baseline)`],
            ["Older peer videos trained on", int(check.train_videos)],
          ]} />
          <p className="muted c1-note">Trained on the matched peers' videos aged 21 days or more and scored on their newest two weeks.
            Below {num(data.settings.weak_below, 2)}, or with fewer than {data.settings.min_newest} newest videos, the peer evidence
            counts as weak and the channel gets no suggestion.{check.weak && check.reason ? ` Here: ${check.reason}.` : ""}</p>
        </>
      )}
    </Card>
  );
}

function Suggestions({ channel }: { channel: PeerChannel }) {
  const empty = channel.status === "no_similar_peer" ? "No suggestions: this channel has no similar peer."
    : channel.status === "weak" ? "No suggestions: the peer evidence for this channel is weak."
      : "No practice value is “Works for both” outside this channel's typical practice.";
  return (
    <Card title="Suggestions">
      {channel.suggestions.length ? (
        <ol className="c1-suggestions" aria-label={`Suggestions for ${channel.channel_name}`}>
          {channel.suggestions.map((s) => (
            <li key={s.rank}>
              <Badge tone="ok">{s.verdict}</Badge>
              <div>
                <strong>{s.text}</strong>
                <p className="muted">{s.label}: Derana model {pp(s.derana_effect)} · peer model {pp(s.peer_effect)}</p>
                {s.note && <Note note={s.note} />}
              </div>
            </li>
          ))}
        </ol>
      ) : <p>{empty}</p>}
      <p className="muted c1-note">An effect is the mean change in predicted chance when the practice is set to the value, in
        percentage points (pp). The two models predict different labels, so their numbers are compared by direction only, never
        with each other. These are patterns in past videos, not proof that a change will help.</p>
    </Card>
  );
}

function Classes({ channel, margin }: { channel: PeerChannel; margin: number }) {
  const { classes } = channel;
  const up = pp(margin);
  return (
    <Card title="Classes of the compared values"
      info={`Works for both: both effects above ${up}. Avoid: both below ${pp(-margin)}. Peer only: the peer effect above ${up} and the Derana effect 0 or below. Unclear: anything else.`}>
      {classes ? (
        <>
          <KeyValues rows={[["Works for both", int(classes.works_for_both)], ["Peer only", int(classes.peer_only)],
            ["Avoid", int(classes.avoid)], ["Unclear", int(classes.unclear)]]} />
          <details className="c1-details">
            <summary>All compared practice values ({channel.effects.length})</summary>
            <TableWrap label={`Compared practice values of ${channel.channel_name}`}>
              <table className="table table--compact">
                <thead>
                  <tr>
                    <th scope="col">Practice</th>
                    <th scope="col">Value</th>
                    <th scope="col" className="c1-num">Derana model</th>
                    <th scope="col" className="c1-num">Peer model</th>
                    <th scope="col">Class</th>
                  </tr>
                </thead>
                <tbody>
                  {channel.effects.map((e, i) => (
                    <tr key={i}>
                      <th scope="row">{e.label}</th>
                      <td>{e.value_text}{e.typical_bin ? " (typical)" : ""}</td>
                      <td className="c1-num">{pp(e.derana_effect)}</td>
                      <td className="c1-num">{pp(e.peer_effect)}</td>
                      <td>{e.verdict}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          </details>
        </>
      ) : <p>Not compared: no peer model passed the check for this channel.</p>}
    </Card>
  );
}

function Overview({ data }: { data: PeersResponse }) {
  return (
    <Card title="All Derana channels">
      <TableWrap label="Peer comparison by Derana channel">
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Derana channel</th>
              <th scope="col">Matched peers (similarity)</th>
              <th scope="col" className="c1-num">Peer model ROC-AUC</th>
              <th scope="col">Status</th>
              <th scope="col" className="c1-num">Works for both</th>
              <th scope="col" className="c1-num">Suggestions</th>
            </tr>
          </thead>
          <tbody>
            {data.channels.map((c) => {
              const matched = c.candidates.filter((p) => p.matched);
              return (
                <tr key={c.channel_name}>
                  <th scope="row">{c.channel_name}</th>
                  <td>{matched.length ? matched.map((p) => `${p.peer} (${num(p.similarity)})`).join(", ") : "No similar peer"}</td>
                  <td className="c1-num">{num(c.check.roc_auc)}</td>
                  <td><StatusBadge channel={c} /></td>
                  <td className="c1-num">{c.classes ? int(c.classes.works_for_both) : DASH}</td>
                  <td className="c1-num">{c.suggestions.length}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </TableWrap>
    </Card>
  );
}

function Limitations({ data }: { data: PeersResponse }) {
  const { counts, settings } = data;
  return (
    <Notice>
      <strong>Limitations.</strong>
      <ul className="c1-limits">
        <li>One practice at a time: each effect changes one practice while all the others stay fixed. Linked practices (length and
          content type, title length and title words, the Sinhala and Latin shares) are not moved together, so some values set this
          way may never occur together on a real video.</li>
        <li>Few peers: at most {settings.top_peers} per channel, from {counts.peers} in all; {counts.targets - counts.matched} of
          the {counts.targets} Derana channels have none.</li>
        <li>The cut-offs ({pp(settings.margin)}, a similarity of {num(settings.min_similarity, 1)}, a check ROC-AUC
          of {num(settings.weak_below, 2)}) were fixed in advance, not tested. There are no intervals and no correction for the many
          values compared, so the classes are descriptive.</li>
        <li>Peer views and text come from one snapshot. The Derana effects use videos the run 5 models were trained on, so they
          describe the models, not a fresh test.</li>
      </ul>
    </Notice>
  );
}

export function PeersPage() {
  const state = useApi((signal) => getPeers(signal), []);
  const [chosen, setChosen] = useState("");
  return (
    <div className="c1-page">
      <PageHeader eyebrow={C1_EYEBROW} title="Peer comparison"
        description="Which publishing practices go with better results both on a Derana channel and on similar public channels: an outside view beside the Derana models, correlational, not causal." />
      {(state.status === "idle" || state.status === "loading") && <Loading variant="cards" rows={5} label="Loading the peer comparison…" />}
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="Component 1 peer comparison" />}
      {state.status === "success" && (() => {
        const data = state.data;
        const first = data.channels.find((c) => c.status === "compared") ?? data.channels[0];
        const channel = data.channels.find((c) => c.channel_name === chosen) ?? first;
        return (
          <>
            <p className="c1-asof">Saved results of a single run · freeze {data.freeze_id} · not updated nightly</p>
            <Intro data={data} />
            <Notes data={data} />
            <Headline data={data} />
            {channel && (
              <section className="c1-peer-channel" aria-label="Selected Derana channel">
                <div className="c1-selects">
                  <Select id="c1-peers-channel" label="Derana channel" value={channel.channel_name} onChange={setChosen}
                    options={data.channels.map((c) => ({ value: c.channel_name, label: c.channel_name }))} />
                </div>
                <div className="c1-columns">
                  <Peers channel={channel} data={data} />
                  <Check channel={channel} data={data} />
                </div>
                <Suggestions channel={channel} />
                <Classes channel={channel} margin={data.settings.margin} />
              </section>
            )}
            <Overview data={data} />
            <Limitations data={data} />
          </>
        );
      })()}
    </div>
  );
}
