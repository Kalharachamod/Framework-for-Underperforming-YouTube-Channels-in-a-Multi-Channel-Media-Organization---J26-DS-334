import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Card, Notice, Select, StatCard, StatGrid, TableWrap } from "../../components/common/ui";
import { taxonomy, type SignalCode } from "./researchData";

type SampleComment = { id: string; text: string; signal: SignalCode; actionable: "YES" | "NO" | "UNCLEAR"; theme?: string };
const themes = [
  { id: "full", title: "Upload full performances", action: "Upload", topic: "Example performance A", format: "Full performance", texts: ["Please upload the full version of performance A.", "Me performance A eke full video eka dannako.", "මේ ඉදිරිපත් කිරීමේ සම්පූර්ණ වීඩියෝ එක දාන්න."], count: 12, signal: "EXPLICIT_CONTENT_REQUEST" },
  { id: "group", title: "Re-upload a missing group song", action: "Re-upload", topic: "Example group song B", format: "Group-song video", texts: ["Please re-upload group song B; I cannot find it now.", "Group song B eka aye upload karannako.", "ඉවත් කළ group song B එක නැවත දාන්න."], count: 7, signal: "EXPLICIT_CONTENT_REQUEST" },
  { id: "season", title: "Start another season sooner", action: "Start another season", topic: "Example programme", format: "New programme season", texts: ["Please start another season of this programme soon.", "Thawa season ekak ikmanata patan gannako."], count: 4, signal: "CONTENT_CHANGE_PREFERENCE" },
  { id: "interview", title: "Publish an interview with the guest", action: "Interview", topic: "Example guest C", format: "Interview", texts: ["Please interview guest C about their musical journey.", "Guest C ekka interview ekak karannako."], count: 2, signal: "EXPLICIT_CONTENT_REQUEST" },
] satisfies { id: string; title: string; action: string; topic: string; format: string; texts: string[]; count: number; signal: SignalCode }[];

// Entirely constructed fixtures, independent of private datasets and model outputs.
const requestRows: SampleComment[] = themes.flatMap((theme) => Array.from({ length: theme.count }, (_, i) => ({
  id: `sample-${theme.id}-${i + 1}`, text: theme.texts[i % theme.texts.length], signal: theme.signal, actionable: "YES", theme: theme.id,
})));
const otherGroups: { signal: SignalCode; count: number; text: string; actionable: SampleComment["actionable"] }[] = [
  { signal: "INFORMATION_NEED", count: 8, text: "What time does this programme air?", actionable: "NO" },
  { signal: "CONTENT_QUALITY_FEEDBACK", count: 9, text: "The sound was difficult to hear in this episode.", actionable: "NO" },
  { signal: "TOPICAL_INTEREST_OR_DISCUSSION", count: 7, text: "I disagree with the judging decision in this round.", actionable: "NO" },
  { signal: "ORDINARY_REACTION", count: 6, text: "ලස්සනට ගායනා කළා!", actionable: "NO" },
  { signal: "SPAM_OR_IRRELEVANT", count: 3, text: "Unrelated promotional message in this constructed example.", actionable: "NO" },
  { signal: "UNCLEAR", count: 2, text: "That one again? Context is unavailable.", actionable: "UNCLEAR" },
];
const sampleRows: SampleComment[] = [...requestRows, ...otherGroups.flatMap((group) => Array.from({ length: group.count }, (_, i) => ({
  id: `sample-${group.signal}-${i + 1}`, text: group.text, signal: group.signal, actionable: group.actionable,
})))];
const label = (signal: SignalCode) => taxonomy.find(([code]) => code === signal)![1];

export function SampleOutputDashboard() {
  const [signal, setSignal] = useState("all");
  const [themeId, setThemeId] = useState(themes[0].id);
  const [sourceType, setSourceType] = useState("channel");
  const [sourceId, setSourceId] = useState("");
  const [episode, setEpisode] = useState("all");
  const [scope, setScope] = useState({ type: "channel", id: "Synthetic programme collection", episode: "all" });
  const [scopeMessage, setScopeMessage] = useState("");
  // Three fictional episodes demonstrate scope filtering without YouTube calls.
  const scopedRows = sampleRows.filter((_, index) => scope.episode === "all" || String(index % 3 + 1) === scope.episode);
  function applyScope() {
    if (!sourceId.trim()) {
      setScopeMessage("Enter a source ID or link to label this sample preview. No live lookup is performed.");
      return;
    }
    setScope({ type: sourceType, id: sourceId.trim(), episode: sourceType === "video" ? "1" : episode });
    setSignal("all");
    setScopeMessage("Sample scope updated. The figures below come from fictional episode records, not the entered YouTube source.");
  }
  const selected = themes.find((theme) => theme.id === themeId)!;
  const evidence = scopedRows.filter((row) => row.theme === themeId);
  const visible = scopedRows.filter((row) => signal === "all" || row.signal === signal);
  const requests = scopedRows.filter((row) => row.actionable === "YES").length;
  const unclear = scopedRows.filter((row) => row.actionable === "UNCLEAR").length;
  return <div className="c2-page c2-stack">
    <header className="c2-hero"><div className="c2-hero__body"><p className="c2-kicker">Proposed output · Interactive illustration</p><h1>Audience requests and discussion dashboard</h1><p>See the eight audience signals, then explore what viewers repeatedly ask for and the comments behind each request group.</p><div className="c2-hero__actions"><Link className="button" to="/component-2">Back to research progress</Link><Badge tone="warn">Synthetic sample · not experiment results</Badge></div></div></header>
    <Card title="Why this helps a content team"><div className="c2-stack"><p>Move from manually collecting comments and repeating separate prompts to one programme-wise workflow: choose a source, inspect the eight audience signals, identify recurring requests, and open the supporting comments.</p><div className="c2-two"><div><strong>Programme and episode context</strong><p>Review a programme playlist, an individual episode or a channel collection without mixing unrelated shows.</p></div><div><strong>Evidence behind the summary</strong><p>See what viewers ask for, how many comments support each theme, and which comments need clarification.</p></div></div><p className="provenance">Intended workflow benefit, not yet measured superiority over general-purpose summarization. Improved engagement has not been established.</p></div></Card>
    <Notice>This is a proposed output demonstration using constructed comments and counts. No YouTube collection, model inference or automatic request extraction runs here. Repeated fixture wording illustrates the layout; counts are not unique viewers or measured demand prevalence.</Notice>
    <Card title="Choose a source and episode"><form className="c2-stack" onSubmit={(event) => { event.preventDefault(); applyScope(); }}>
      <div className="c2-sample-inputs"><Select id="sample-source-type" label="Source type" value={sourceType} onChange={setSourceType} options={[{ value: "channel", label: "Channel ID / link" }, { value: "playlist", label: "Programme playlist ID / link" }, { value: "video", label: "Video / episode ID or link" }]} />
      <div className="field"><label htmlFor="sample-source-id">YouTube source ID or link</label><input id="sample-source-id" type="text" maxLength={200} value={sourceId} onChange={(event) => setSourceId(event.target.value)} placeholder="Enter channel, playlist or video ID / URL" aria-describedby="sample-source-help" /></div>
      <Select id="sample-episode" label="Episode scope (fictional catalogue)" value={sourceType === "video" ? "1" : episode} onChange={setEpisode} disabled={sourceType === "video"} options={[{ value: "all", label: "All three sample episodes" }, { value: "1", label: "Sample episode 1" }, { value: "2", label: "Sample episode 2" }, { value: "3", label: "Sample episode 3" }]} /></div>
      <p id="sample-source-help" className="provenance">Preview controls only. IDs label the preview; they do not load real videos. Episode choices come from a fixed fictional catalogue. A live version would list playlist videos or use a verified programme mapping, including Dream Star episodes or news bulletins.</p>
      <div><button type="submit" className="button c2-methodology-cta">Update sample scope</button></div>
      {scopeMessage && <p role="status">{scopeMessage}</p>}
      <p aria-label="Applied sample scope"><strong>Applied sample scope:</strong> {scope.type} · {scope.id} · {scope.episode === "all" ? "All sample episodes" : `Sample episode ${scope.episode}`}</p>
      <p className="provenance">Live collection must report accessible comments, pagination, reply coverage, disabled/deleted comments and any collection cap. An ID alone does not guarantee every comment or instant results.</p>
    </form></Card>
    <StatGrid label="Illustrative output totals"><StatCard label="Sample comments" value={scopedRows.length} hint="Constructed demonstration records" /><StatCard label="Actionable request examples" value={requests} hint="Assigned in the fixture, not model predictions" /><StatCard label="Request themes" value={themes.filter((theme) => scopedRows.some((row) => row.theme === theme.id)).length} hint="Groups with a distinct action and subject" /><StatCard label="Needs clarification" value={unclear} hint="Actionability is separate from primary signal" tone="warn" /></StatGrid>
    <section className="c2-stack" aria-labelledby="sample-signals-title"><h2 id="sample-signals-title">How are the sample comments distributed?</h2><p>Select a signal to inspect its example comments. Counts include all eight categories; they are not classifier accuracy scores.</p><div className="c2-sample-signals">{taxonomy.map(([code, title]) => {
      const count = scopedRows.filter((row) => row.signal === code).length;
      return <button className="c2-sample-signal" key={code} type="button" aria-pressed={signal === code} onClick={() => setSignal(signal === code ? "all" : code)}><span>{title}</span><strong>{count}</strong><small>{(100 * count / scopedRows.length).toFixed(1)}% of sample</small></button>;
    })}</div></section>
    <section className="c2-stack" aria-labelledby="sample-requests-title"><h2 id="sample-requests-title">What are viewers asking for most often?</h2><p>Ranked by illustrative actionable-comment count. New-season requests are shown as programme-planning feedback, not as videos that must already exist in the catalogue.</p><div className="c2-sample-layout"><div className="c2-stack">{themes.map((theme) => { const count = scopedRows.filter((row) => row.theme === theme.id).length; return <button type="button" className="c2-sample-theme" key={theme.id} aria-pressed={themeId === theme.id} disabled={count === 0} onClick={() => setThemeId(theme.id)}><span>{theme.title}</span><strong>{count} comments</strong><span className="c2-sample-track" aria-hidden="true"><span style={{ width: `${100 * count / Math.max(requests, 1)}%` }} /></span><small>{(100 * count / Math.max(requests, 1)).toFixed(0)}% of actionable examples</small></button>; })}</div>
      <Card title="Evidence for the selected request"><div className="c2-stack" aria-live="polite"><h3>{selected.title}</h3><dl className="c2-terms"><div><dt>Requested action</dt><dd>{selected.action}</dd></div><div><dt>Topic / subject</dt><dd>{selected.topic}</dd></div><div><dt>Requested format</dt><dd>{selected.format}</dd></div><div><dt>Comment count</dt><dd>{evidence.length} constructed records · {new Set(evidence.map((row) => row.text)).size} distinct example wordings</dd></div></dl>{Array.from(new Set(evidence.map((row) => row.text))).map((text) => <blockquote className="c2-sample-quote" key={text}>{text}</blockquote>)}<p className="provenance">Illustrative evidence only. Real grouping must preserve the requested subject and format, handle duplicates, and be checked against human-reviewed examples.</p></div></Card></div></section>
    <Card title="Inspect sample comments"><div className="c2-stack"><Select id="sample-signal-filter" label="Filter sample comments by signal" value={signal} onChange={setSignal} options={[{ value: "all", label: "All eight signals" }, ...taxonomy.map(([value, title]) => ({ value, label: title }))]} /><p role="status" aria-label="Filtered sample comment count">{visible.length} sample comments shown</p><TableWrap label="Constructed comment examples"><table className="table"><thead><tr><th scope="col">Sample comment</th><th scope="col">Primary signal</th><th scope="col">Actionability</th></tr></thead><tbody>{visible.map((row) => <tr key={row.id}><td>{row.text}</td><td>{label(row.signal)}</td><td>{row.actionable}</td></tr>)}</tbody></table></TableWrap></div></Card>
    <p className="provenance">This preview explains the intended product experience. Reliable classification, request extraction and semantic grouping remain research tasks; no trained-model performance is implied.</p>
  </div>;
}
