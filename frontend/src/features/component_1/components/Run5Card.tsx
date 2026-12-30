import { ErrorState } from "../../../components/common/States";
import { Badge, Card, StatCard, StatGrid, TableWrap } from "../../../components/common/ui";
import { useApi } from "../../../hooks/useApi";
import { int, num, pct } from "../../../utils/format";
import { getRun5, type Run5Response } from "../api";

/** Run 5 (text-style features), an added experiment shown beside the run 4 results and never in their place. Hidden
 * while loading and when the export has no run 5 results; both warnings are shown with every run 5 number. */
const STRATEGIES = { similarity_weighted: "Similarity-weighted", channel_only: "Channel-only", traditional_pooled: "Traditional pooling" };
const AGAINST = { traditional_pooled: "traditional pooling", channel_only: "the channel-only model" };
const signed = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(3)}`;

function Warnings({ data }: { data: Run5Response }) {
  return (
    <aside className="notice c1-run5__warnings" aria-label="Run 5 warnings">
      <p><strong>{data.warnings.test_week_reused}</strong></p>
      <p><strong>{data.warnings.upload_day_text}</strong></p>
    </aside>
  );
}

function Primary({ data }: { data: Run5Response }) {
  const p = data.primary;
  const outcome = p.met ? "the interval of run 5 minus run 4 is entirely above 0, on the reused test week, so this is not a fresh test."
    : p.high < 0 ? "the interval of run 5 minus run 4 is entirely below 0." : "the interval of run 5 minus run 4 includes 0.";
  return (
    <>
      <StatGrid label="Run 5 against run 4">
        <StatCard label="Run 5, similarity-weighted" value={num(p.run5)}
          hint={`Mean ROC-AUC per channel; ${p.channels} channels, ${int(p.videos)} test videos`} />
        <StatCard label="Run 4, similarity-weighted (main result)" value={num(p.run4)} hint="Same metric, same test videos" />
        <StatCard label="Run 5 minus run 4" value={signed(p.difference)}
          hint={`95% interval ${signed(p.low)} to ${signed(p.high)}; paired, ${int(p.resamples)} resamples, seed ${p.seed}`} />
      </StatGrid>
      <ul className="c1-rules">
        <li>
          {p.met ? <Badge tone="ok">Met</Badge> : <Badge tone="bad">Not met</Badge>}
          <div>
            <strong>Text-style features help (pre-registered rule)</strong>
            <p className="muted">Met only if the 95% interval of run 5 minus run 4 is entirely above 0. Here {outcome}</p>
          </div>
        </li>
      </ul>
    </>
  );
}

function Beside({ data }: { data: Run5Response }) {
  return (
    <TableWrap label="Run 5 beside run 4 on the test week">
      <table className="table table--compact">
        <thead>
          <tr>
            <th scope="col">Model</th>
            <th scope="col" className="c1-num">Run 5, mean ROC-AUC per channel</th>
            <th scope="col" className="c1-num">Run 4, mean ROC-AUC per channel</th>
            <th scope="col" className="c1-num">Run 5, ROC-AUC all videos</th>
            <th scope="col" className="c1-num">Run 4, ROC-AUC all videos</th>
            <th scope="col" className="c1-num">Run 5, PR-AUC</th>
            <th scope="col" className="c1-num">Run 4, PR-AUC</th>
          </tr>
        </thead>
        <tbody>
          {data.strategies.map((s) => (
            <tr key={s.strategy}>
              <th scope="row">{STRATEGIES[s.strategy] ?? s.strategy}</th>
              <td className="c1-num">{num(s.run5.mean_channel_roc_auc)}</td>
              <td className="c1-num">{num(s.run4.mean_channel_roc_auc)}</td>
              <td className="c1-num">{num(s.run5.roc_auc)}</td>
              <td className="c1-num">{num(s.run4.roc_auc)}</td>
              <td className="c1-num">{num(s.run5.pr_auc)}</td>
              <td className="c1-num">{num(s.run4.pr_auc)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}

function Shap({ data }: { data: Run5Response }) {
  return (
    <div>
      <h3>What the run 5 model looks at</h3>
      <p>The {data.text_features} text columns get <strong>{pct(data.shap.text_share)}</strong> of the average size of the
        model's pushes (SHAP). The {data.shap.top.length} largest:</p>
      <TableWrap label="Largest pushes of the run 5 model">
        <table className="table table--compact">
          <thead><tr><th scope="col">Input</th><th scope="col" className="c1-num">Average push (log-odds)</th><th scope="col">Kind</th></tr></thead>
          <tbody>
            {data.shap.top.map((f) => (
              <tr key={f.feature}>
                <th scope="row">{f.label}</th>
                <td className="c1-num">{f.value.toFixed(2)}</td>
                <td>{f.text ? <Badge tone="neutral">Text style</Badge> : "Run 4 input"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="muted c1-note">This describes the model, not what causes views. It does not show that changing a title would
        bring more views.</p>
    </div>
  );
}

function Content({ data }: { data: Run5Response }) {
  return (
    <>
      <p><Badge tone="neutral">Added experiment, beside the main results, not instead</Badge></p>
      <p>Run 4 with {data.text_features} text-style features added: the form of each video's title, description and tags
        (length, punctuation, scripts, emoji, links, hashtags and the number of tags), never their words or topics.
        Everything else on this page, the top opportunities and "Plan a video" use run 4 (Plan a video adds a run 5 line
        when a title, description or number of tags is filled).</p>
      <Warnings data={data} />
      <Primary data={data} />
      <Beside data={data} />
      <p className="muted c1-note">{data.comparisons.map((c) => `Run 5 similarity-weighted minus ${AGAINST[c.against] ?? c.against}: ${signed(c.difference)} (95% interval ${signed(c.low)} to ${signed(c.high)}).`).join(" ")}{" "}
        Described, not tested; the intervals are not corrected for the number of comparisons. Trained on {int(data.train_videos)} videos,
        tested on the same {int(data.test_videos)} as run 4.</p>
      <Shap data={data} />
    </>
  );
}

export function Run5Card() {
  const state = useApi((signal) => getRun5(signal), []);
  if (state.status === "error" && state.error.code === "not_found") return null;  // not exported: nothing to show
  if (state.status !== "success" && state.status !== "error") return null;
  return (
    <Card title="Added experiment: text-style features (run 5)"
      info="Pre-registered in docs/component_1_run5_plan.md before any run 5 result existed. Run 4 stays the main result.">
      {state.status === "error" ? <ErrorState error={state.error} onRetry={state.reload} what="Run 5 results" />
        : <Content data={state.data} />}
    </Card>
  );
}
