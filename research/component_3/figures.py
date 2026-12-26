"""Paper figures drawn from the tables that ``reproduce.build`` makes, so every figure matches a checked table.

    python -m research.component_3.reproduce --figures

Each figure is saved as PNG (for slides) and PDF (for the paper) in research/component_3/results/<snapshot>/figures/.
A figure is skipped, not failed, when its table is missing. Bridge score 2.1 is drawn in the accent colour;
every other method is grey, so the reader can find our method at a glance.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no window: works on servers and in tests
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

BRIDGE = "Bridge score 2.1"
ACCENT = "#2563eb"
GREY = "#9ca3af"
INK = "#111827"
MUTED = "#6b7280"
# Fixed colours per method for line charts, so a method keeps its colour in every figure.
LINE_COLOURS = {BRIDGE: ACCENT, "PPR": "#ea580c", "Shared commenters": "#059669", "Jaccard": "#7c3aed",
                "Topic similarity": "#db2777", "Louvain": "#6b7280", "Bridge score 2.0": "#0891b2"}
PREDICTOR_NAMES = {"activity": "Activity", "size_product": "Size × size", "shared": "Shared commenters",
                   "bridge": "Bridge score 2.1", "bridge_k20": "Bridge, k = 20", "ppr": "PPR", "topic": "Topic",
                   "shared_x_activity": "Shared × activity", "bridge_x_activity": "Bridge × activity"}


def _style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#d1d5db", "axes.labelcolor": INK,
        "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.spines.top": False,
        "axes.spines.right": False, "xtick.color": MUTED, "ytick.color": INK, "axes.grid": True,
        "grid.color": "#e5e7eb", "grid.linewidth": 0.6, "legend.frameon": False, "figure.dpi": 100,
    })


def _title(fig, text: str) -> None:
    """Figure-level title, left-aligned to the figure edge so long method labels never push it off the page."""
    fig.suptitle(text, x=0.02, ha="left", fontsize=10, fontweight="bold", color=INK)


def _save(fig, out_dir: Path, name: str) -> list[Path]:
    fig.tight_layout()
    paths = [out_dir / f"{name}.png", out_dir / f"{name}.pdf"]
    fig.savefig(paths[0], dpi=200)
    fig.savefig(paths[1])
    plt.close(fig)
    return paths


def _ranked_bars(df: pd.DataFrame, value: str, title: str, xlabel: str, out_dir: Path, name: str,
                 low: str | None = None, high: str | None = None) -> list[Path]:
    d = df.sort_values(value)
    fig, ax = plt.subplots(figsize=(6.2, 0.32 * len(d) + 1.0))
    colours = [ACCENT if m == BRIDGE else GREY for m in d["method"]]
    err = None
    if low and high and low in d and high in d:
        err = [(d[value] - d[low]).clip(lower=0), (d[high] - d[value]).clip(lower=0)]
    ax.barh(d["method"], d[value], color=colours, height=0.6, xerr=err,
            error_kw={"ecolor": MUTED, "elinewidth": 0.8, "capsize": 2})
    ends = d[high] if err is not None else d[value]
    for y, (v, end) in enumerate(zip(d[value], ends)):
        ax.text(end + 0.01, y, f"{v:.3f}", va="center", fontsize=7.5, color=MUTED)
    ax.set_xlim(0, max(1.0, float(ends.max()) + 0.08))
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    _title(fig, title)
    ax.set_xlabel(xlabel)
    ax.grid(axis="y", visible=False)
    return _save(fig, out_dir, name)


def significant_pairs(t: pd.DataFrame, out_dir: Path) -> list[Path]:
    d = t.sort_values("shared_commenters")
    fig, ax = plt.subplots(figsize=(6.6, 0.34 * len(d) + 1.1))
    y = range(len(d))
    ax.hlines(y, d["expected_shared"], d["shared_commenters"], color="#cbd5e1", linewidth=2)
    ax.scatter(d["expected_shared"], y, color=GREY, s=28, zorder=3, label="Expected by chance (null model)")
    ax.scatter(d["shared_commenters"], y, color=ACCENT, s=28, zorder=3, label="Observed shared commenters")
    ax.set_yticks(list(y), d["pair"])
    _title(fig, "Significant channel pairs: observed vs expected overlap")
    ax.set_xlabel("Commenters shared by the two channels")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", fontsize=7.5)
    return _save(fig, out_dir, "fig_significant_pairs")


def fake_accounts(t: pd.DataFrame, out_dir: Path) -> list[Path]:
    """Mean rank of the target pair after the stealthy attack (1 = attacker reached the top)."""
    cols = {c: int(c.split()[-1]) for c in t.columns if c.startswith(("stealthy", "single_account"))}
    if not cols:
        return []
    d = t.set_index("method")[list(cols)].rename(columns=cols)
    d = d[sorted(d.columns)]
    shown = [m for m in LINE_COLOURS if m in d.index][:5]
    fig, ax = plt.subplots(figsize=(6.2, 4.0))
    for m in shown:
        ax.plot(d.columns, d.loc[m], marker="o", markersize=4, linewidth=2.4 if m == BRIDGE else 1.4,
                color=LINE_COLOURS[m], label=m, zorder=3 if m == BRIDGE else 2)
    ax.set_xscale("log")
    ax.set_xticks(list(d.columns), [str(c) for c in d.columns])
    ax.invert_yaxis()
    ax.set_ylim(top=0.8)
    _title(fig, "Stealthy fake-account attack, with the filter on")
    ax.set_xlabel("Fake accounts injected (log scale)")
    ax.set_ylabel("Mean rank of target channel (1 = top)")
    ax.legend(fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3)
    return _save(fig, out_dir, "fig_fake_accounts")


def pair_growth(t: pd.DataFrame, out_dir: Path) -> list[Path]:
    d = t.assign(method=t["predictor"].map(lambda p: PREDICTOR_NAMES.get(p, p)))
    return _ranked_bars(d, "spearman", "Pair growth: which predictor ranks growing pairs best",
                        "Spearman correlation with new shared commenters (95 % CI)", out_dir, "fig_pair_growth",
                        "spearman_low", "spearman_high")


def sparse_data(t: pd.DataFrame, out_dir: Path) -> list[Path]:
    fracs = sorted(c for c in t.columns if c != "method")
    d = t.set_index("method")
    fig, ax = plt.subplots(figsize=(6.2, 3.6))
    for m in d.index:
        colour = LINE_COLOURS.get(m, GREY)
        ax.plot([float(f) * 100 for f in fracs], d.loc[m, fracs], marker="o", markersize=4, color=colour,
                linewidth=2.4 if m == BRIDGE else 1.4, label=m, zorder=3 if m == BRIDGE else 2)
    ax.set_xticks([float(f) * 100 for f in fracs], [f"{float(f):.0%}" for f in fracs])
    ax.set_ylim(0, 1)
    _title(fig, "Stability with less data")
    ax.set_xlabel("Share of comments kept")
    ax.set_ylabel("Spearman with full-data ranking")
    ax.legend(fontsize=7.5, loc="lower right")
    return _save(fig, out_dir, "fig_sparse_data")


def sensitivity_filter(t: pd.DataFrame, out_dir: Path) -> list[Path]:
    d = t.iloc[::-1]
    fig, ax = plt.subplots(figsize=(6.2, 0.26 * len(d) + 1.1))
    colours = [ACCENT if s == "default" else GREY for s in d["setting"]]
    ax.barh(d["setting"], d["jaccard_with_default"], color=colours, height=0.6)
    for y, (j, n) in enumerate(zip(d["jaccard_with_default"], d["significant_pairs"])):
        ax.text(j + 0.01, y, f"{j:.2f}  ({n} pairs)", va="center", fontsize=7.5, color=MUTED)
    ax.set_xlim(0, 1.25)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    _title(fig, "Filter settings barely change the significant pairs")
    ax.set_xlabel("Overlap with default significant pairs (Jaccard)")
    ax.grid(axis="y", visible=False)
    return _save(fig, out_dir, "fig_sensitivity_filter")


def draw_all(tables: dict[str, pd.DataFrame], out_dir: Path) -> list[Path]:
    """Draw every figure whose table exists; return the files written."""
    _style()
    out_dir.mkdir(parents=True, exist_ok=True)
    plan = [
        ("significant_pairs", significant_pairs),
        ("hidden_links", lambda t, o: _ranked_bars(t, "mrr", "Hidden-link prediction",
                                                   "Mean reciprocal rank (higher is better)", o, "fig_hidden_links")),
        ("forward_all", lambda t, o: _ranked_bars(t, "mrr", "Forward-in-time test: next channel a commenter joins",
                                                  "Mean reciprocal rank (higher is better)", o, "fig_forward_test")),
        ("fake_accounts_by_method", fake_accounts),
        ("pair_growth_predictors", pair_growth),
        ("sparse_data_spearman", sparse_data),
        ("sensitivity_filter", sensitivity_filter),
    ]
    written: list[Path] = []
    for table, draw in plan:
        if table in tables and not tables[table].empty:
            written += draw(tables[table], out_dir)
    return written
