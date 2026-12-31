import { Link } from "react-router-dom";
import { Badge, Card, PageHeader } from "../../../components/common/ui";
import { C1_EYEBROW } from "../components/C1States";

/** Static description of the Component 1 method. It shows no model results: they are on the Predictions page. */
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
  {
    title: "Text-style features (added experiment)",
    text: "An added experiment, reported beside the main results and never in their place: the same models with features describing the form of each video's title, description and tags (length, punctuation, scripts, emoji, links, hashtags and the number of tags), never their words or topics. Two warnings apply: the test week was reused, so it is not a fresh test, and the text was fetched after the videos were published and is assumed to be the text of the upload day.",
  },
];

const TIMELINE: { when: string; what: string; status: "done" | "in progress" | "planned"; link?: string }[] = [
  { when: "21 Oct 2026", what: "Nightly data collection started (54 nights, none missed)", status: "done" },
  { when: "6 Dec 2026", what: "Data loader, freeze code, channel-relative labels and features", status: "done" },
  { when: "14 Dec 2026", what: "Data freeze (cutoff 13 Dec 23:59)", status: "done" },
  { when: "14 Dec 2026", what: "3 strategies x 4 models, tuned on validation; final test run once", status: "done" },
  { when: "14 Dec 2026", what: "Cold-start test, SHAP explanations, manipulation resilience test", status: "done" },
  { when: "14–15 Dec 2026", what: "Predictions page on the dashboard", status: "done" },
  { when: "15 Dec 2026", what: "Top opportunities, confidence levels, predicted class, normalized indicators", status: "done" },
  { when: "15–19 Dec 2026", what: "Research paper", status: "in progress" },
  { when: "28 Dec 2026", what: "Holdout test on unseen channels", status: "done", link: "/c1/holdout" },
  { when: "29 Dec 2026", what: "Added experiment: text-style features of the title, description and tags (run 5)", status: "done", link: "/c1/predictions" },
  { when: "29 Dec 2026", what: "Holdout test repeated with the run 5 models (a second look)", status: "done", link: "/c1/holdout" },
  { when: "31 Dec 2026", what: "Peer comparison with similar public channels (correlational, pre-registered)", status: "done", link: "/c1/peers" },
  { when: "Jan 2027", what: "Final report and presentation", status: "planned" },
];

export function MethodologyPage() {
  return (
    <div className="c1-page">
      <PageHeader eyebrow={C1_EYEBROW} title="Model & Methodology"
        description="How Component 1 predicts channel-specific growth opportunities with pooled learning." />

      <section className="c1-results-banner" aria-label="Results status">
        <Badge tone="ok">Results available</Badge>
        <p>Models are trained and the final test is done. The results are on the <Link to="/c1/predictions">Predictions</Link> page.</p>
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
              <span>{t.link ? <Link to={t.link}>{t.what}</Link> : t.what}</span>
              <span className={`c1-timeline__status c1-timeline__status--${t.status.replace(" ", "-")}`}>{t.status}</span>
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}
