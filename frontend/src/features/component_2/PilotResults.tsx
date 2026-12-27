import { useState } from "react";
import { Link } from "react-router-dom";
import { Card, Badge } from "../../components/common/ui";
import { results } from "./pilotMetrics";
import "./pilot.css";

const baseline = results[0];
const percent = (a: number, b: number) => (100 * a / b).toFixed(1) + "%";
const delta = (a: number, b: number) => (a > b ? "+" : "") + (a - b).toFixed(3);

export function PilotResults() {
  const [metric, setMetric] = useState<"macro" | "micro">("macro");
  const [selected, select] = useState("Balanced target + count");
  const row = results.find(r => r.name === selected)!;
  const sorted = [...results].sort((a, b) => b[metric] - a[metric]);
  const label = metric === "macro" ? "Macro-F1" : "Micro-F1";
  return <div className="c2-page c2-trial">
    <div className="c2-row"><Link to="/component-2">← Research progress</Link><Badge tone="warn">AI-labelled pilot · 17 Dec 2026</Badge></div>
    <header><span className="c2-kicker">Component 2 · Entertainment</span>
      <h1>Who gets praised or criticised?</h1>
      <p>2,000 comments across 14 programmes. Models trained on 1,600 comments and were compared on 300 from 67 separate videos. The 100 audit comments were excluded.</p></header>
    <div className="trial-summary">
      <div><small>Highest Macro-F1</small><strong>0.299</strong>Balanced target + count</div>
      <div><small>Highest Micro-F1</small><strong>0.612</strong>Original model</div>
      <div><small>Pair types detected</small><strong>11 → 21 <small>/ 30</small></strong>Original vs balanced target + count</div>
    </div>
    <div className="trial-split">
      <Card title="Compare target and sentiment models">
        <div className="trial-toggle">{(["macro","micro"] as const).map(k=><button type="button" key={k} aria-pressed={metric===k} onClick={()=>setMetric(k)}>{k==="macro"?"Macro":"Micro"}-F1</button>)}</div>
        <p>{metric==="macro"?"Each of the 30 pair types has equal weight.":"All pair predictions are pooled, giving common labels more influence."} Select a model to inspect its errors.</p>
        {sorted.map(r=><button type="button" className="trial-bar" aria-label={r.name + " " + r[metric].toFixed(3) + " " + label} key={r.name} aria-pressed={selected===r.name} onClick={()=>select(r.name)}>
          <span>{r.name}</span><i><i style={{width:percent(r[metric],1)}} /></i><b>{r[metric].toFixed(3)}</b>
        </button>)}
        <small>{label} · Scale 0 to 1 · Higher is better</small>
      </Card>
      <div className="c2-stack">
        <Card title="Selected model"><div aria-live="polite">
          <h3>{row.name}</h3>
          <dl>{[["Macro-F1",row.macro.toFixed(3)],["Micro-F1",row.micro.toFixed(3)],["Fully correct comments",row.exact+" / 300"],["Pair types detected",row.coverage+" / 30"],["Correct pairs",row.tp],["Extra pairs",row.fp],["Missed pairs",row.fn]].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
          <p>Compared with the original model, Macro-F1 changed by {delta(row.macro,baseline.macro)} and Micro-F1 by {delta(row.micro,baseline.micro)}.</p>
        </div></Card>
        <Card title="What changed?"><p>Predicting the number of targets before assigning sentiment helped detect more label types. It also produced 165 extra pairs, up from 104. Fully correct comments fell from 169 to 157.</p><p>These scores measure agreement with AI labels. Human evaluation is still pending.</p></Card>
      </div>
    </div>
    <div className="c2-two">
      <Card title="Human and AI label agreement"><p>Among 531 training comments, all targets matched on 377 and all target–sentiment pairs matched on 322. Demand labels matched on 486 (91.5%, κ = 0.602).</p><p>This comparison used a shared guide. It does not measure agreement between independent human reviewers.</p></Card>
      <Card title="SPARSHA · Guest requests"><p>Five accounts requested Chamara Ranawaka across three videos. Six requested Chamara Weerasinghe across four videos. Three requested both, giving eight distinct accounts.</p><p>Exploratory name matching using AI labels. Later guest appearances remain unverified.</p></Card>
    </div>
  </div>;
}
