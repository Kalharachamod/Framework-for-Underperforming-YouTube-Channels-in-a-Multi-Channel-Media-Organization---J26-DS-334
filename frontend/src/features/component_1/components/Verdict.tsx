import { Badge, Card, TableWrap } from "../../../components/common/ui";
import { DASH, int, num, pct } from "../../../utils/format";
import type { Level, PredictionsResponse } from "../api";

/** `short` is for a column that is already called "Predicted". */
export function ClassBadge({ above, short = false }: { above: boolean; short?: boolean }) {
  const text = above ? "above" : "not above";
  return <Badge tone={above ? "ok" : "neutral"}>{short ? text.replace(/^./, (c) => c.toUpperCase()) : `Predicted ${text}`}</Badge>;
}

export function ConfidenceBadge({ level }: { level: Level }) {
  return <Badge tone={level === "High" ? "ok" : level === "Medium" ? "neutral" : "warn"}>{level}</Badge>;
}

const RULE: Record<Level, string> = {
  High: "At least 100 training videos of the channel, and inside its usual range",
  Medium: "20 to 99 training videos, and inside its usual range",
  Low: "Fewer than 20 training videos, or outside its usual range",
};

/** What the class and the confidence level mean, with the check of the levels on the validation videos. */
export function HowToRead({ data }: { data: PredictionsResponse }) {
  const { classification: c, confidence_check: check } = data;
  const right = check.filter((r) => r.videos > 0).map((r) => r.correct / r.videos);
  const alike = right.length > 1 && Math.max(...right) - Math.min(...right) <= 0.05;
  return (
    <Card title="How to read the class and the confidence">
      <p>A video is <strong>predicted above</strong> its channel's usual views when its chance is at least {pct(c.threshold, 1)}. This
        cut gave the best balance (F1) on the validation videos, from before the test. It is below 50%, so a chance of 45% already
        counts as above. On the test videos the class was right for {pct(c.accuracy, 1)}; always saying "not above" is right
        for {pct(c.majority_accuracy, 1)}. Precision {num(c.precision)}, recall {num(c.recall)}, F1 {num(c.f1)}.</p>
      <p><strong>Confidence</strong> says how much evidence is behind a prediction, not how likely it is to be right.{" "}
        {alike && "On the validation videos the levels were right almost equally often."}</p>
      <TableWrap label="Confidence levels">
        <table className="table table--compact">
          <thead><tr><th scope="col">Confidence</th><th scope="col">Rule</th><th scope="col" className="c1-num">Validation videos</th><th scope="col" className="c1-num">Class was right</th></tr></thead>
          <tbody>
            {check.map((r) => (
              <tr key={r.level}>
                <th scope="row"><ConfidenceBadge level={r.level} /></th>
                <td>{RULE[r.level]}</td>
                <td className="c1-num">{int(r.videos)}</td>
                <td className="c1-num">{r.videos ? pct(r.correct / r.videos) : DASH}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="muted c1-note">Usual range: the length is within the middle 90% of the channel's training videos, at least 5 of them
        were published at that hour, and the wait since the previous upload is not longer than for 95% of them.</p>
    </Card>
  );
}
