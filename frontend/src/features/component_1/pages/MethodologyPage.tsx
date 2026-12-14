import { Link } from "react-router-dom";
import { Badge, Card, PageHeader } from "../../../components/common/ui";
import { C1_EYEBROW } from "../components/C1States";

/** Static description of the planned Component 1 method. It shows no model results: none exist yet. */
const STEPS: { title: string; text: string }[] = [
  {
    title: "Normalised indicators",
    text: "Raw views cannot be compared across channels of different sizes, so each video is described by size-independent indicators such as views per subscriber, views per day, and likes and comments per thousand views.",
  },
  {
    title: "Channel-relative growth labels",
    text: "Each video is labelled against its own channel's baseline (for example above the channel's typical performance, or in its top quartile), so success means growth relative to that channel, not raw popularity.",
  },
  {
    title: "Similarity-weighted pooled learning",
    text: "Channels with little history borrow strength from niche-similar channels: training examples from similar channels are weighted by how similar they are, instead of fitting each small channel alone.",
  },
  {
    title: "Tree-based baselines",
    text: "Random Forest, XGBoost and LightGBM are trained on the same features and labels, so the pooled model can be compared against standard per-channel and unpooled approaches.",
  },
  {
    title: "Explanations and confidence",
    text: "SHAP values explain which indicators drive each predicted opportunity, and every prediction carries a confidence level so managers can see how far to trust it.",
  },
  {
    title: "Time-based and holdout evaluation",
    text: "Models are trained on earlier collection days and tested on later ones, never the reverse, and are finally checked on a held-out set of channels that is never used for training or tuning.",
  },
];

const TIMELINE: { when: string; what: string; status: "done" | "in progress" | "planned" }[] = [
  { when: "21 Oct 2026", what: "Nightly data collection started (54 nights, none missed)", status: "done" },
  { when: "6 Dec 2026", what: "Data loader, freeze code, channel-relative labels and features", status: "done" },
  { when: "14 Dec 2026", what: "Data freeze (cutoff 13 Dec 23:59)", status: "done" },
  { when: "14 Dec 2026", what: "3 strategies x 4 models, tuned on validation; final test run once", status: "done" },
  { when: "14 Dec 2026", what: "Cold-start test, SHAP explanations, manipulation resilience test", status: "done" },
  { when: "15–19 Dec 2026", what: "Research paper", status: "in progress" },
  { when: "22 Dec 2026", what: "Capital Maharaja holdout test", status: "planned" },
  { when: "24–26 Dec 2026", what: "Predictions page on the dashboard", status: "planned" },
  { when: "Jan 2027", what: "Final report and presentation", status: "planned" },
];

export function MethodologyPage() {
  return (
    <div className="c1-page">
      <PageHeader eyebrow={C1_EYEBROW} title="Model & Methodology"
        description="How Component 1 will predict channel-specific growth opportunities with pooled learning." />

      <section className="c1-results-banner" aria-label="Results status">
        <Badge tone="warn">Results in development</Badge>
        <p><strong>No model results yet.</strong> No model has been trained, so this page shows no scores, accuracy,
          SHAP values or similarity weights. Results will appear here only after the evaluation described below.</p>
        <p className="muted">What exists today is the nightly data collection: see <Link to="/c1/collection">Data Collection</Link> and <Link to="/c1/portfolio">Channel Portfolio</Link>.</p>
      </section>

      <Card title="Approach">
        <ol className="c1-steps">
          {STEPS.map((s) => (
            <li key={s.title}>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
      </Card>

      <Card title="Timeline">
        <ol className="c1-timeline" aria-label="Project timeline">
          {TIMELINE.map((t) => (
            <li key={t.what}>
              <span className="c1-timeline__when">{t.when}</span>
              <span>{t.what}</span>
              <span className={`c1-timeline__status c1-timeline__status--${t.status.replace(" ", "-")}`}>{t.status}</span>
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}
