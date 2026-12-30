import { ErrorState, Loading } from "../../../components/common/States";
import { Badge, Card, Notice, PageHeader, StatCard, StatGrid, TableWrap } from "../../../components/common/ui";
import { useApi } from "../../../hooks/useApi";
import { DASH, int, num, pct } from "../../../utils/format";
import { getHoldout, type HoldoutResponse } from "../api";
import { C1_EYEBROW } from "../components/C1States";

/** The holdout test (Refinement 3), as exported: aggregate results and channels by number only. It never names the
 * other network or its channels and shows no channel id, video or observation. */
const day = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const signed = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(3)}`;
const range = (low: number, high: number) => `${num(low)} to ${num(high)}`;
const STRATEGIES = { similarity_weighted: "Similarity-weighted (most similar Derana channel)", traditional_pooled: "Traditional pooling",
  channel_only: "Channel-only (a constant here)" };
const MODELS = { similarity_weighted: "Similarity-weighted", majority_class: "Majority class (always “not above baseline”)" };

function Intro({ data }: { data: HoldoutResponse }) {
  const failed = data.rules.filter((r) => !r.met).length;
  return (
    <section className="c1-results-banner" aria-label="About this test">
      {failed ? <Badge tone="bad">Pre-registered rules not met: {failed} of {data.rules.length}</Badge>
        : <Badge tone="ok">Pre-registered rules met</Badge>}
      <p>The final models were tested on <strong>{data.channels_in_export} channels of another media network the models never saw</strong>:
        none of their videos was used for training, tuning or any choice. Videos published {day(data.period.first_day)} to{" "}
        {day(data.period.last_day)}: {int(data.videos)} could be scored, from {data.channels_scored} of those channels, and{" "}
        {data.channels_in_metric} channels had enough videos to count in the primary metric. Each unseen channel was scored by the
        saved model of its most similar Derana channel. Nothing was retrained.</p>
    </section>
  );
}

function Headline({ data }: { data: HoldoutResponse }) {
  const of = (name: string) => data.strategies.find((s) => s.strategy === name);
  const ours = of("similarity_weighted");
  const pooled = of("traditional_pooled");
  const { primary, difference: diff } = data;
  return (
    <StatGrid label="Holdout results">
      <StatCard label="Unseen channels, primary metric" value={num(primary.estimate)}
        hint={`Mean ROC-AUC per channel over ${data.channels_in_metric} channels; 95% interval ${range(primary.low, primary.high)}`} />
      <StatCard label="Derana test week, same metric" value={num(data.derana_test.estimate)}
        hint={`${data.derana_test.channels} Derana channels; described for comparison, not tested`} />
      <StatCard label="ROC-AUC, all holdout videos" value={num(ours?.roc_auc)}
        hint={`All ${int(data.videos)} videos pooled; traditional pooling ${num(pooled?.roc_auc)}`} />
      <StatCard label="Similarity-weighted minus traditional pooling" value={signed(diff.estimate)}
        hint={`Primary metric; 95% interval ${signed(diff.low)} to ${signed(diff.high)}`} />
      <StatCard label="Holdout videos scored" value={int(data.videos)}
        hint={`${int(data.above_baseline)} above their own channel's baseline (${pct(data.above_baseline / data.videos)})`} />
    </StatGrid>
  );
}

function Rules({ data }: { data: HoldoutResponse }) {
  const { primary, difference: diff } = data;
  const outcome = { generalizes: `Lower end of the interval: ${num(primary.low)}`,
    similarity_helps: `Interval: ${signed(diff.low)} to ${signed(diff.high)}` };
  return (
    <Card title="Pre-registered rules">
      <ul className="c1-rules">
        {data.rules.map((r) => (
          <li key={r.rule}>
            {r.met ? <Badge tone="ok">Met</Badge> : <Badge tone="bad">Not met</Badge>}
            <div>
              <strong>{r.label}</strong>
              <p className="muted">{r.criterion}. {outcome[r.rule]}.</p>
            </div>
          </li>
        ))}
      </ul>
      <p className="c1-note">Both rules and every setting of this test were written down in {data.pre_registered} and pushed to GitHub
        before any holdout data was read. The test ran once (commit {data.run_git_commit.slice(0, 7)}) and is reported whatever the
        result. {data.rules.every((r) => !r.met) && "Neither rule is met: this test does not show that the models generalize to unseen channels, or that choosing the model by similarity beats traditional pooling there."}</p>
    </Card>
  );
}

function Strategies({ data }: { data: HoldoutResponse }) {
  return (
    <Card title="Models compared">
      <TableWrap label="Models on the holdout channels">
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col" className="c1-num">Mean ROC-AUC per channel (primary)</th>
              <th scope="col" className="c1-num">ROC-AUC, all videos</th>
              <th scope="col" className="c1-num">PR-AUC</th>
            </tr>
          </thead>
          <tbody>
            {data.strategies.map((s) => (
              <tr key={s.strategy}>
                <th scope="row">{STRATEGIES[s.strategy] ?? s.strategy}</th>
                <td className="c1-num">{num(s.mean_channel_roc_auc)}</td>
                <td className="c1-num">{num(s.roc_auc)}</td>
                <td className="c1-num">{num(s.pr_auc)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="muted c1-note">ROC-AUC is the chance that the model ranks an above-baseline video over another one; 0.5 is
        guessing. The channel-only model has no history for an unseen channel, so it gives every video the same chance.
        PR-AUC of guessing is the share of videos above baseline, {num(data.above_baseline / data.videos)}.</p>
    </Card>
  );
}

function Classes({ data }: { data: HoldoutResponse }) {
  return (
    <Card title="Predicted class against the majority baseline">
      <TableWrap label="Predicted class on the holdout channels">
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col" className="c1-num">Predicted above</th>
              <th scope="col" className="c1-num">Accuracy</th>
              <th scope="col" className="c1-num">Balanced accuracy</th>
              <th scope="col" className="c1-num">Precision</th>
              <th scope="col" className="c1-num">Recall</th>
              <th scope="col" className="c1-num">F1</th>
            </tr>
          </thead>
          <tbody>
            {data.classification.map((c) => (
              <tr key={c.model}>
                <th scope="row">{MODELS[c.model] ?? c.model}</th>
                <td className="c1-num">{pct(c.predicted_positive_rate)}</td>
                <td className="c1-num">{num(c.accuracy)}</td>
                <td className="c1-num">{num(c.balanced_accuracy)}</td>
                <td className="c1-num">{c.precision === null ? "undefined" : num(c.precision)}</td>
                <td className="c1-num">{num(c.recall)}</td>
                <td className="c1-num">{num(c.f1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="muted c1-note">“Above baseline” from a chance of {num(data.threshold)} on, the threshold chosen on the Derana
        validation period and not re-tuned. Always predicting “above baseline” would give F1 {num(data.f1_all_positive)}. These are
        secondary metrics, without intervals.</p>
    </Card>
  );
}

function Channels({ data }: { data: HoldoutResponse }) {
  return (
    <Card title="Per channel (anonymized)"
      info="Channels are numbered, not named. Each was scored by the saved model of the Derana channel with the most similar profile (cosine similarity, from data before the test week). A channel counts in the primary metric with at least 10 scored videos and both results.">
      <TableWrap label="Holdout channels by number">
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Channel</th>
              <th scope="col" className="c1-num">Videos</th>
              <th scope="col" className="c1-num">Above baseline</th>
              <th scope="col" className="c1-num">ROC-AUC, similarity-weighted</th>
              <th scope="col" className="c1-num">ROC-AUC, traditional pooling</th>
              <th scope="col" className="c1-num">PR-AUC</th>
              <th scope="col">In primary metric</th>
              <th scope="col">Scored by (Derana neighbour)</th>
              <th scope="col" className="c1-num">Similarity</th>
            </tr>
          </thead>
          <tbody>
            {data.channels.map((c) => (
              <tr key={c.channel}>
                <th scope="row">Channel {c.channel}</th>
                <td className="c1-num">{int(c.videos)}</td>
                <td className="c1-num">{int(c.above_baseline)}</td>
                <td className="c1-num">{num(c.roc_auc)}</td>
                <td className="c1-num">{num(c.roc_auc_traditional_pooled)}</td>
                <td className="c1-num">{num(c.pr_auc)}</td>
                <td>{c.counted ? <Badge tone="ok">Yes</Badge> : <Badge tone="neutral">No, too few</Badge>}</td>
                <td>{c.neighbour}</td>
                <td className="c1-num">{num(c.similarity)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="muted c1-note">{DASH} means not defined: a channel whose scored videos are all on one side of its baseline has no
        ROC-AUC. A ROC-AUC on a channel with few videos is very uncertain.</p>
    </Card>
  );
}

function Limitations({ data }: { data: HoldoutResponse }) {
  return (
    <Notice>
      <strong>Limitations.</strong>
      <ul className="c1-limits">
        <li>The export has {data.channels_in_export} channels; {data.channels_scored} had scored videos and only{" "}
          {data.channels_in_metric} count in the primary metric. The week is the same as the Derana test week.</li>
        <li>The intervals resample videos within the {data.channels_in_metric} counted channels ({int(data.resamples)} resamples,
          seed {data.seed}), so they do not cover other channels, other weeks or other models.</li>
        <li>The overall ROC-AUC pools all videos, so the largest channels weigh most; the primary metric weighs every counted
          channel equally.</li>
        <li>The models, settings and threshold were all chosen on Derana data. This tests them as they are; it does not say how a
          model tuned for these channels would do.</li>
        <li>These channels have no training videos, so they get no confidence levels, opportunities or plan estimates.</li>
      </ul>
    </Notice>
  );
}

export const RUN5_TITLE = "Second look with text-style features (run 5, secondary)";
const EXPLORATORY = "Exploratory, not pre-registered:";

/** The holdout test repeated with the run 5 models (if exported). A secondary look at videos seen before: the original
 * result above stays primary, and its badge and rules are unchanged. Channels by number only, no neighbour names. */
function Run5Block({ data, run5 }: { data: HoldoutResponse; run5: NonNullable<HoldoutResponse["run5"]> }) {
  const originalMet = data.rules.find((r) => r.rule === "generalizes")?.met;
  const { overall, classes, small_channel: small } = run5;
  const value = (r: (typeof run5.rules)[number]) => r.rule === "generalizes_run5"
    ? `B (run 5): ${num(r.estimate)}, 95% interval ${range(r.low, r.high)}`
    : `Estimate ${signed(r.estimate)}, 95% interval ${signed(r.low)} to ${signed(r.high)}`;
  const moved = (from: number, to: number) => (to < from ? "fell" : to > from ? "rose" : "stayed");
  return (
    <Card title={RUN5_TITLE}>
      <p><Badge tone="neutral">The result above stays primary</Badge></p>
      <aside className="notice c1-run5__warnings" aria-label="Holdout run 5 warnings">
        <p><strong>{run5.warnings.holdout_seen_before}</strong></p>
        <p><strong>{run5.warnings.upload_day_text}</strong></p>
      </aside>
      <p>The same {int(run5.videos)} holdout videos, scored once more with the run 5 models: the run 4 inputs plus 20 text-style
        features of the title, description and tags. B is similarity-weighted (the run 5 model of the most similar Derana channel),
        A is traditional pooling. The rules were written in {run5.pre_registered}, “{run5.section}”, before any run 5 result
        existed; the run ended at commit {run5.run_git_commit.slice(0, 7)} and is reported whatever the result.</p>
      <ul className="c1-rules" aria-label="Holdout run 5 rules">
        {run5.rules.map((r) => (
          <li key={r.rule}>
            {r.met ? <Badge tone="ok">Met</Badge> : <Badge tone="bad">Not met</Badge>}
            <div>
              <strong>{r.label}</strong>
              <p className="muted">{r.criterion}. {value(r)}.</p>
              {r.rule === "generalizes_run5" && r.met && originalMet === false && (
                <p>A second look at videos seen before: it does not overturn the original “not met” above.</p>
              )}
            </div>
          </li>
        ))}
      </ul>
      <p className="c1-note"><em>{EXPLORATORY}</em> the ROC-AUC of B over all {int(run5.videos)} holdout videos{" "}
        {moved(overall.run4.roc_auc, overall.run5.roc_auc)} from {num(overall.run4.roc_auc)} (run 4) to {num(overall.run5.roc_auc)} (run
        5), while the primary metric {moved(overall.run4.mean_channel_roc_auc, overall.run5.mean_channel_roc_auc)} from{" "}
        {num(overall.run4.mean_channel_roc_auc)} to {num(overall.run5.mean_channel_roc_auc)}. The overall measure also depends on how
        scores compare across channels; the primary metric ranks videos within each channel.</p>
      <p className="c1-note"><em>{EXPLORATORY}</em> at the run 5 threshold {num(classes.threshold)} (Derana validation week, not
        re-tuned), B predicts {pct(classes.predicted_positive_rate)} of holdout videos as above baseline, and its accuracy
        ({num(classes.accuracy)}) is {classes.accuracy < classes.majority_accuracy ? "below" : "not below"} that of always saying
        “not above” ({num(classes.majority_accuracy)}).</p>
      <TableWrap label="Holdout channels by number, run 5">
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Channel</th>
              <th scope="col" className="c1-num">Videos</th>
              <th scope="col">In primary metric</th>
              <th scope="col" className="c1-num">ROC-AUC, B (run 5)</th>
              <th scope="col" className="c1-num">ROC-AUC, B (run 4)</th>
              <th scope="col" className="c1-num">ROC-AUC, A (run 5)</th>
            </tr>
          </thead>
          <tbody>
            {run5.channels.map((c) => (
              <tr key={c.channel}>
                <th scope="row">Channel {c.channel}</th>
                <td className="c1-num">{int(c.videos)}</td>
                <td>{c.counted ? <Badge tone="ok">Yes</Badge> : <Badge tone="neutral">No, too few</Badge>}</td>
                <td className="c1-num">{num(c.roc_auc)}</td>
                <td className="c1-num">{num(c.roc_auc_run4)}</td>
                <td className="c1-num">{num(c.roc_auc_traditional_pooled)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="muted c1-note">Same neighbours as above: each channel was scored by the run 5 model of the same Derana channel
        as in the original test. {DASH} means not defined.</p>
      {small && (
        <p className="c1-note"><em>{EXPLORATORY}</em> channel {small.channel} ({int(small.videos)} videos) went from {num(small.run4)}{" "}
          to {num(small.run5)}, which alone moves the mean by {signed(small.contribution)} of the {signed(small.gain)} change.
          {small.others.channels > 0 && small.others.run5 !== null && small.others.run4 !== null
            && ` The other ${small.others.channels} counted channels average ${num(small.others.run5)} with run 5 and ${num(small.others.run4)} with run 4.`}</p>
      )}
      <p className="muted c1-note">The intervals resample videos within the {run5.channels_in_metric} counted channels
        ({int(run5.resamples)} resamples, seed {run5.seed}, paired) and are not corrected for the number of comparisons. Only the
        three rules are claims.</p>
    </Card>
  );
}

export function HoldoutPage() {
  const state = useApi((signal) => getHoldout(signal), []);
  return (
    <div className="c1-page">
      <PageHeader eyebrow={C1_EYEBROW} title="Holdout validation"
        description="How the saved models did on channels they had never seen, tested once with rules fixed in advance." />
      {(state.status === "idle" || state.status === "loading") && <Loading variant="cards" rows={5} label="Loading the holdout test…" />}
      {state.status === "error" && <ErrorState error={state.error} onRetry={state.reload} what="Component 1 holdout test" />}
      {state.status === "success" && (
        <>
          <p className="c1-asof">Saved results of a single run · models of {state.data.training_freeze}, not retrained · not updated nightly</p>
          <Intro data={state.data} />
          <Headline data={state.data} />
          <Rules data={state.data} />
          <div className="c1-columns">
            <Strategies data={state.data} />
            <Classes data={state.data} />
          </div>
          <Channels data={state.data} />
          <Limitations data={state.data} />
          {state.data.run5 && <Run5Block data={state.data} run5={state.data.run5} />}
        </>
      )}
    </div>
  );
}
