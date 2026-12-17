import { useState } from "react";
import { Fold } from "../../../components/common/Fold";
import { Icon } from "../../../components/common/Icon";
import { EmptyState, ErrorState, Loading } from "../../../components/common/States";
import { Badge, TableWrap } from "../../../components/common/ui";
import { useApi } from "../../../hooks/useApi";
import { int, label, num, pct } from "../../../utils/format";
import { component3Api } from "../api";
import { Provenance } from "../ContextBar";
import { useResearch } from "../ResearchContext";
import type { AttackResult, LinkPredictionMethod, SignificantPair, TrustResponse } from "../types";

const BRIDGE = "audience_bridge_score";
const METHOD: Record<string, string> = {
  audience_bridge_score: "Audience Bridge Score", audience_bridge_score_tuned: "Audience Bridge Score, tuned",
  audience_bridge_score_2_0: "Audience Bridge Score, version 2.0",
  ppr_diffusion: "PPR diffusion", ppr_unweighted: "PPR diffusion, unweighted", metapath2vec_similarity: "metapath2vec",
  topic_similarity: "Topic similarity", louvain: "Louvain", shared_commenters: "Shared commenters", jaccard: "Jaccard",
  popularity: "Channel size",
};
const MATRIX = [BRIDGE, "audience_bridge_score_2_0", "ppr_diffusion", "jaccard", "shared_commenters", "louvain"];
const RULE: Record<string, string> = {
  link_spam: "Spam links", repeated_text: "Repeated text", burst: "Rapid bursts", coordinated_text: "Coordinated text",
  synchronised: "Synchronised accounts", same_videos: "Same set of videos",
};
const name = (m: string) => METHOD[m] ?? label(m);
const pairName = (p: SignificantPair) => `${p.channel_a_name ?? p.channel_a} – ${p.channel_b_name ?? p.channel_b}`;
const rank = (v: number | null) => (v === null ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(1));
const attackName = (attack: string, bots: number) =>
  attack === "single_account" ? "1 account, many comments" : `${int(bots)} ${attack === "naive" ? "simple bots" : "stealthy accounts"}`;

function Missing({ what }: { what: string }) {
  return <EmptyState title={`${what} has not been run for this snapshot`}><p>Select another snapshot in the top bar.</p></EmptyState>;
}

function Significance({ data }: { data: TrustResponse["significance"] }) {
  if (data.status === "missing") return <Missing what="The significance test" />;
  const sharing = data.items.filter((p) => p.shared_commenters > 0);
  const found = sharing.filter((p) => p.significant);
  const largest = sharing.reduce<SignificantPair | null>((m, p) => (m === null || p.shared_commenters > m.shared_commenters ? p : m), null);
  const max = Math.max(1, ...found.map((p) => Math.max(p.shared_commenters, p.expected_shared ?? 0)));
  const cards: { kicker: string; p: SignificantPair }[] = [];
  if (largest) cards.push({ kicker: "Most shared commenters", p: largest });
  if (found[0] && found[0] !== largest) cards.push({ kicker: "Strongest after the test", p: found[0] });
  return (
    <>
      <div className="tr-cards">
        {cards.map(({ kicker, p }) => (
          <article className="tr-card" key={kicker}>
            <span className="tr-card__kicker">{kicker}</span>
            <strong>{pairName(p)}</strong>
            <p><b>{int(p.shared_commenters)}</b> shared, <b>{int(p.expected_shared)}</b> expected by chance</p>
            <Badge tone={p.significant ? "ok" : "neutral"}>{p.significant ? "Significant" : "Not significant"}</Badge>
          </article>
        ))}
      </div>
      {found.length === 0 ? <p className="muted">No channel pair shares significantly more commenters than expected.</p> : (
        <>
          <ul className="tr-legend" aria-hidden="true">
            <li><i className="tr-key" /> Shared commenters</li>
            <li><i className="tr-key tr-key--tick" /> Expected by chance</li>
          </ul>
          <ul className="tr-bars" aria-label="Significant channel pairs">
            {found.map((p) => (
              <li key={`${p.channel_a}|${p.channel_b}`} title={`z = ${num(p.z_score, 1)}, q = ${num(p.q_value)}`}>
                <span className="tr-bars__name">{pairName(p)}</span>
                <span className="tr-bars__track" aria-hidden="true">
                  <i style={{ width: `${(p.shared_commenters / max) * 100}%` }} />
                  {p.expected_shared !== null && <em style={{ left: `${(p.expected_shared / max) * 100}%` }} />}
                </span>
                <span className="tr-bars__value"><b>{int(p.shared_commenters)}</b> vs {num(p.expected_shared, p.expected_shared !== null && p.expected_shared < 10 ? 1 : 0)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      <Fold title="All pairs that share commenters" badge={sharing.length}>
        <TableWrap label="Significance of every pair">
          <table className="table table--compact">
            <thead>
              <tr>
                <th scope="col">Channel pair</th>
                {["Shared", "Expected", "z", "p", "q"].map((h) => <th scope="col" className="num" key={h}>{h}</th>)}
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {sharing.map((p) => (
                <tr key={`${p.channel_a}|${p.channel_b}`}>
                  <td>{pairName(p)}</td>
                  <td className="num">{int(p.shared_commenters)}</td>
                  <td className="num">{num(p.expected_shared, 1)}</td>
                  <td className="num">{num(p.z_score, 1)}</td>
                  <td className="num">{num(p.p_value)}</td>
                  <td className="num">{num(p.q_value)}</td>
                  <td>{p.significant ? "Significant" : "Not significant"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </Fold>
    </>
  );
}

function Bots({ data }: { data: TrustResponse["bot_injection"] }) {
  const [filtered, setFiltered] = useState(false);
  if (data.status === "missing") return <Missing what="The fake-account test" />;
  const order = ["naive", "single_account", "stealthy"];
  const attacks = [...new Map(data.items.map((r) => [`${r.attack}|${r.bots}`, { attack: r.attack, bots: r.bots }])).values()]
    .sort((a, b) => order.indexOf(a.attack) - order.indexOf(b.attack) || a.bots - b.bots);
  const find = (method: string, a: { attack: string; bots: number }): AttackResult | undefined =>
    data.items.find((r) => r.method === method && r.attack === a.attack && r.bots === a.bots && r.filtered === filtered);
  const last = data.destinations ?? Math.max(...data.items.map((r) => r.rank_after ?? 1));
  // one blue ramp: the closer the fake bridge is to first place, the darker the cell
  const shade = (v: number | null) => (v === null ? 0 : Math.max(0, 1 - (v - 1) / Math.max(1, last - 1)) ** 2);
  const methods = MATRIX.filter((m) => data.items.some((r) => r.method === m));
  const pairs = data.targets.map((t) => `${t.source_name ?? t.source_channel_id} → ${t.destination_name ?? t.destination_channel_id}`);
  return (
    <>
      <div className="tr-tools">
        <div className="segmented" role="group" aria-label="Manipulation filter">
          {[false, true].map((f) => (
            <button type="button" key={String(f)} className={filtered === f ? "is-active" : ""} aria-pressed={filtered === f} onClick={() => setFiltered(f)}>
              {f ? "With filter" : "Without filter"}
            </button>
          ))}
        </div>
        <span className="tr-scale">Rank of the fake bridge: 1 = attack succeeded <i aria-hidden="true" /> {last} = last</span>
      </div>
      <TableWrap label="Rank of the fake bridge by method and attack">
        <table className="tr-matrix">
          <thead>
            <tr><th scope="col">Method</th>{attacks.map((a) => <th scope="col" key={`${a.attack}|${a.bots}`}>{attackName(a.attack, a.bots)}</th>)}</tr>
          </thead>
          <tbody>
            {methods.map((m) => (
              <tr key={m} className={m === BRIDGE ? "is-main" : undefined}>
                <th scope="row">{name(m)}</th>
                {attacks.map((a) => {
                  const r = find(m, a);
                  const s = shade(r?.rank_after ?? null);
                  return (
                    <td key={`${a.attack}|${a.bots}`} className={s > 0.8 ? "is-dark" : undefined}
                      style={{ background: `rgba(37, 99, 235, ${(0.04 + 0.86 * s).toFixed(2)})` }}
                      title={r ? `${name(m)}: rank ${rank(r.rank_before)} before, ${rank(r.rank_after)} after` : undefined}>
                      {rank(r?.rank_after ?? null)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="tx-note">
        Simulated accounts. Average of {pairs.length} attacked {pairs.length === 1 ? "pair" : "pairs"}: {pairs.join(", ")}.
        {data.embedding_settings === "reduced" && " Reduced embedding settings."}
      </p>
    </>
  );
}

function Filter({ data }: { data: TrustResponse["manipulation_filter"] }) {
  if (data.status === "missing") return <Missing what="The manipulation filter" />;
  const rules = Object.entries(data.comments_per_rule).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...rules.map(([, n]) => n));
  const share = data.comments_before ? (data.comments_removed ?? 0) / data.comments_before : null;
  return (
    <>
      <div className="tr-figures">
        <div><strong>{pct(share, 2)}</strong><span>of comments removed ({int(data.comments_removed)})</span></div>
        <div><strong>{int(data.commenters_removed)}</strong><span>of {int(data.commenters_before)} commenters removed</span></div>
      </div>
      <ul className="tr-bars" aria-label="Comments flagged by each rule">
        {rules.map(([rule, n]) => (
          <li key={rule}>
            <span className="tr-bars__name">{RULE[rule] ?? label(rule)}</span>
            <span className="tr-bars__track" aria-hidden="true">{n > 0 && <i style={{ width: `${(n / max) * 100}%` }} />}</span>
            <span className="tr-bars__value"><b>{int(n)}</b></span>
          </li>
        ))}
      </ul>
    </>
  );
}

function verdict(m: LinkPredictionMethod): string {
  if (m.method === BRIDGE || m.ci_low === null || m.ci_high === null) return "—";
  const word = m.ci_low > 0 ? "Bridge score better" : m.ci_high < 0 ? "Bridge score worse" : "No clear difference";
  return `${word} (${num(m.ci_low)} to ${num(m.ci_high)})`;
}

function Links({ data }: { data: TrustResponse["link_prediction"] }) {
  if (data.status === "missing") return <Missing what="The hidden-link test" />;
  return (
    <>
      {data.embedding_settings === "reduced" && <p><Badge tone="warn">Quick check</Badge> Reduced embedding settings.</p>}
      <ul className="tr-bars" aria-label="Hidden-link score by method">
        {data.items.map((m) => (
          <li key={m.method} className={m.method === BRIDGE ? "is-main" : "is-other"} title={`First guess correct: ${pct(m.hit_at_1)}; AUC ${num(m.auc)}`}>
            <span className="tr-bars__name">{name(m.method)}</span>
            <span className="tr-bars__track" aria-hidden="true"><i style={{ width: `${(m.mrr ?? 0) * 100}%` }} /></span>
            <span className="tr-bars__value"><b>{num(m.mrr)}</b></span>
          </li>
        ))}
      </ul>
      <p className="tx-note">Mean reciprocal rank (0 to 1) over {int(data.items[0]?.queries)} hidden links. The test favours large channels.</p>
      <Fold title="All metrics" badge={data.items.length}>
        <TableWrap label="Hidden-link metrics">
          <table className="table table--compact">
            <thead>
              <tr>
                <th scope="col">Method</th>
                {["MRR", "Hit@1", "Hit@3", "NDCG@5", "AUC"].map((h) => <th scope="col" className="num" key={h}>{h}</th>)}
                <th scope="col">MRR difference (95% interval)</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((m) => (
                <tr key={m.method} className={m.method === BRIDGE ? "is-on" : undefined}>
                  <td>{name(m.method)}</td>
                  <td className="num">{num(m.mrr)}</td>
                  <td className="num">{pct(m.hit_at_1, 1)}</td>
                  <td className="num">{pct(m.hit_at_3, 1)}</td>
                  <td className="num">{num(m.ndcg_at_5)}</td>
                  <td className="num">{num(m.auc)}</td>
                  <td>{verdict(m)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </Fold>
    </>
  );
}

/** Stored trust experiments: is a shared audience more than chance, can it be faked, does the score find hidden links. */
export function TrustPage() {
  const { snapshotId } = useResearch();
  const trust = useApi((s) => component3Api.trust({ snapshotId }, s), [snapshotId]);
  if (trust.status === "loading" || trust.status === "idle") return <Loading variant="cards" label="Loading trust results…" />;
  if (trust.status === "error") return <ErrorState error={trust.error} onRetry={trust.reload} what="Trust results" />;
  const { significance: sig, manipulation_filter: filter, bot_injection: bots, link_prediction: links } = trust.data;
  const ranks = bots.items.filter((r) => r.method === BRIDGE).map((r) => r.best_rank).filter((v): v is number => v !== null);
  const score = links.items.find((m) => m.method === BRIDGE)?.mrr ?? null;
  return (
    <div className="gx tr">
      <section className="xhero gx__hero" aria-label="Trust summary">
        <span className="gx__mark gx__mark--eval" aria-hidden="true"><Icon name="shield" size={32} /></span>
        <div className="xhero__id">
          <h1>Trust &amp; robustness</h1>
          <p>Is a shared audience more than chance, and can fake accounts create one?</p>
        </div>
        <div className="xhero__facts">
          <div><strong>{sig.status === "available" ? `${int(sig.significant_pairs)}/${int(sig.pairs_sharing)}` : "—"}</strong><span>pairs significant</span></div>
          <div><strong>{rank(ranks.length ? Math.min(...ranks) : null)}</strong><span>best rank of a fake bridge</span></div>
          <div><strong>{num(score)}</strong><span>hidden-link score</span></div>
        </div>
      </section>

      <section className="xblock" aria-label="Significance of shared audiences">
        <header className="xblock__head">
          <div>
            <h3>Shared audience compared with chance</h3>
            {sig.status === "available" && <p>{int(sig.pairs_tested)} pairs against {int(sig.samples)} random samples, corrected for multiple tests.</p>}
          </div>
          {sig.after_filter && (
            <Badge tone={sig.after_filter.same_pairs ? "ok" : "warn"}>
              {sig.after_filter.same_pairs ? "Same pairs after filtering" : `${int(sig.after_filter.significant_pairs)} pairs after filtering`}
            </Badge>
          )}
        </header>
        <Significance data={sig} />
      </section>

      <section className="xblock" aria-label="Fake-account test">
        <header className="xblock__head"><div><h3>Fake-account test</h3><p>Accounts added between channels that share no commenter.</p></div></header>
        <Bots data={bots} />
      </section>

      <div className="xgrid xgrid--2">
        <section className="xblock" aria-label="Manipulation filter results">
          <header className="xblock__head"><div><h3>Manipulation filter</h3><p>Effect on the collected comments.</p></div></header>
          <Filter data={filter} />
        </section>
        <section className="xblock" aria-label="Hidden-link test">
          <header className="xblock__head"><div><h3>Hidden-link test</h3><p>How well each method finds a channel that was hidden from it.</p></div></header>
          <Links data={links} />
        </section>
      </div>

      <Provenance snapshotId={trust.data.snapshot_id} extra={trust.data.note} />
    </div>
  );
}
