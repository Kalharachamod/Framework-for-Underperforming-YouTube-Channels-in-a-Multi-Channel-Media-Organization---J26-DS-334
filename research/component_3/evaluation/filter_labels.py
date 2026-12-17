"""How accurate is the manipulation filter on real comments? Hand labels of a blind sample.

    python -m research.component_3.evaluation.filter_labels make  --snapshot rs-...     # writes the workbook
    python -m research.component_3.evaluation.filter_labels score --snapshot rs-...     # after labelling
    python -m research.component_3.evaluation.filter_labels score --snapshot rs-... --second other.xlsx

``make`` draws 150 flagged comments (stratified by rule, because the rules differ in size by a factor of 500)
and 150 unflagged ones, shuffles them and writes an Excel workbook that does not say which is which. The answer
key is a separate file. ``score`` weights every stratum back to its real size and reports:

  precision     share of flagged comments that the labeller also calls fake
  missed share  share of unflagged comments that the labeller calls fake
  recall        share of all fake comments that the filter flags; imprecise when few are found among the unflagged

95 % intervals come from Beta posteriors (Jeffreys prior) per stratum. "Not sure" rows are left out and counted.
A label is one person's judgement from public text and timing, not proof that an account is a bot.

The workbook holds public comment text. It stays in the ignored data folder. It shows no commenter ids, but
comments can mention other users by @name, so do not publish it.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from research.component_3.evaluation import experiment_store as store
from research.component_3.evaluation import robustness as rb
from research.component_3.preprocessing import manipulation_filter as mf
from shared.utils import snapshots

KIND = "filter_labels"
WORKBOOK, KEY, META = "comments_to_label.xlsx", "answer_key.parquet", "sample.json"
FAKE, GENUINE, UNSURE = "Fake / spam", "Genuine", "Not sure"
LABELS = (FAKE, GENUINE, UNSURE)
UNFLAGGED = "not_flagged"
PRIORITY = ("link_spam", "same_videos", "synchronised", "coordinated_text", "burst", "repeated_text")  # rarest first
SIZES = {"link_spam": 20, "same_videos": 20, "synchronised": 20, "coordinated_text": 35}    # at most; the rest is shared
COLUMNS = ["No.", "Comment", "Your label", "Channel", "Video", "Posted (Sri Lanka time)",
           "Comments by this account", "Other accounts with the same text", "Nearest comments by this account", "Note"]


def strata(comments: pd.DataFrame, config: mf.FilterConfig = mf.FilterConfig()) -> pd.Series:
    """One stratum per comment: its rarest matching rule, or ``not_flagged``."""
    flags = mf.flag_comments(comments, config)
    out = pd.Series(UNFLAGGED, index=comments.index)
    for rule in reversed(PRIORITY):
        out[flags[rule]] = rule
    return out


def draw(stratum: pd.Series, per_side: int = 150, seed: int = 42) -> pd.Index:
    """Shuffled index of the sampled comments."""
    rng = np.random.default_rng(seed)
    have = stratum.value_counts()
    take = {r: min(n, int(have.get(r, 0))) for r, n in SIZES.items()}
    take["burst"] = min((per_side - sum(take.values())) // 2, int(have.get("burst", 0)))
    take["repeated_text"] = min(per_side - sum(take.values()), int(have.get("repeated_text", 0)))
    take[UNFLAGGED] = min(per_side, int(have.get(UNFLAGGED, 0)))
    parts = [rng.choice(stratum.index[stratum == r], size=n, replace=False) for r, n in take.items() if n > 0]
    if not parts:
        raise ValueError("the snapshot has no comments to label")
    return pd.Index(rng.permutation(np.concatenate(parts)))


def _gap(seconds: float) -> str:
    size = abs(seconds)
    value, unit = (size, "s") if size < 120 else (size / 60, "min") if size < 7200 else \
        (size / 3600, "h") if size < 172800 else (size / 86400, "days")
    return f"{value:.0f} {unit} {'later' if seconds >= 0 else 'earlier'}"


def sheet(comments: pd.DataFrame, sample: pd.Index, channels: pd.DataFrame, videos: pd.DataFrame) -> pd.DataFrame:
    """What the labeller sees: the comment and neutral context, for flagged and unflagged comments alike."""
    names = dict(zip(channels["channel_id"], channels["channel_name"]))
    titles = dict(zip(videos["video_id"], videos["title"]))
    by_account = comments[comments["author_channel_id"].isin(comments.loc[sample, "author_channel_id"].dropna())] \
        .groupby("author_channel_id")
    norm = comments["comment_text"].map(mf.normalise)
    authors = comments["author_channel_id"].groupby(norm).nunique()
    rows = []
    for number, i in enumerate(sample, 1):
        c = comments.loc[i]
        own = by_account.get_group(c["author_channel_id"]) if pd.notna(c["author_channel_id"]) else comments.loc[[i]]
        gaps = (own["published_at"] - c["published_at"]).dt.total_seconds().drop(i)
        near = gaps.loc[gaps.abs().sort_values(kind="stable").index[:5]]
        lines = [f"{_gap(s)} | {names.get(own.at[j, 'channel_id'], '?')} | {str(titles.get(own.at[j, 'video_id'], '?'))[:40]} | "
                 f"{str(own.at[j, 'comment_text'])[:80]}" for j, s in near.items()]
        rows.append([number, c["comment_text"], None, names.get(c["channel_id"]), titles.get(c["video_id"]),
                     c["published_at"].tz_convert("Asia/Colombo").strftime("%Y-%m-%d %H:%M:%S"), len(own),
                     max(0, int(authors.get(norm[i], 1)) - 1) if norm[i] else None, "\n".join(lines) or "none", None])
    return pd.DataFrame(rows, columns=COLUMNS)


def write_workbook(table: pd.DataFrame, path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    guide, ws = wb.active, wb.create_sheet("Label")
    guide.title = "Read first"
    body, bold = Font(name="Arial", size=11), Font(name="Arial", size=11, bold=True)
    edit = PatternFill("solid", fgColor="FFF2CC")
    line = Border(bottom=Side(style="thin", color="BFBFBF"))
    last = len(table) + 1
    lines = [
        ("How to label", None),
        ("What to do", "Open the sheet 'Label'. For every row choose a label in the yellow column. Change nothing else. Save as .xlsx."),
        (FAKE, "The comment looks automated, promotional, or part of a group posting together."),
        (GENUINE, "A real viewer could have written it. Short comments, emoji, strong opinions and bad spelling are still genuine."),
        (UNSURE, "You cannot decide. Better than guessing."),
        ("Context", "Use the account's nearest comments, the time between them, and how many other accounts posted the same text."),
        ("Repeating", "An excited fan may post the same words twice. Choose Fake only if the pattern looks like a machine or a campaign."),
        ("Be fair", "Some rows were flagged by the filter and some were not. Do not try to guess which. Judge each row by itself."),
        ("Example", "'Congratulations! So proud of you', one comment by the account: Genuine"),
        ("Example", "'Earn money fast, message me on WhatsApp', posted under six videos in one minute: Fake / spam"),
        ("Labelled so far", f"=COUNTA(Label!$C$2:$C${last})"),
        ("Total", f"=COUNT(Label!$A$2:$A${last})"),
    ]
    for r, (a, b) in enumerate(lines, 1):
        guide.cell(r, 1, a).font = Font(name="Arial", size=16, bold=True) if r == 1 else bold
        cell = guide.cell(r, 2, b)
        cell.font, cell.alignment = body, Alignment(wrap_text=True, vertical="top", horizontal="left")
        guide.cell(r, 1).alignment = Alignment(vertical="top")
    guide.column_dimensions["A"].width, guide.column_dimensions["B"].width = 22, 95

    ws.append(list(table.columns))
    for r, row in enumerate(table.itertuples(index=False), 2):
        for c, value in enumerate(row, 1):
            if value is None or pd.isna(value):
                continue
            cell = ws.cell(r, c)
            if isinstance(value, str):
                cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)[:3000]
                cell.data_type = "s"            # a comment that starts with "=" is text, never a formula
            else:
                cell.value = value
    widths = [6, 60, 16, 22, 34, 20, 14, 16, 70, 24]
    for c, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(c)].width = width
        head = ws.cell(1, c)
        head.font, head.fill = Font(name="Arial", size=11, bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
        head.alignment = Alignment(wrap_text=True, vertical="center")
        for r in range(2, last + 1):
            ws.cell(r, c).font, ws.cell(r, c).border = body, line
            ws.cell(r, c).alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[1].height = 48
    for r in range(2, last + 1):
        ws.cell(r, 3).fill = edit
        tall = max(sum(1 + len(line) // (w - 4) for line in str(v or "").split("\n"))
                   for v, w in ((ws.cell(r, 2).value, 60), (ws.cell(r, 5).value, 34), (ws.cell(r, 9).value, 70)))
        ws.row_dimensions[r].height = min(15 * tall + 4, 300)
    choice = DataValidation(type="list", formula1='"' + ",".join(LABELS) + '"', allow_blank=True, showErrorMessage=True)
    choice.error = "Choose one of: " + ", ".join(LABELS)
    ws.add_data_validation(choice)
    choice.add(f"C2:C{last}")
    ws.conditional_formatting.add(f"C2:C{last}", FormulaRule(formula=['$C2<>""'], fill=PatternFill("solid", bgColor="E2EFDA")))
    ws.freeze_panes = "D2"
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)


def read_labels(path: Path) -> pd.Series:
    """No. -> label; empty rows are left out. Unknown labels are an error, not silently dropped."""
    t = pd.read_excel(path, sheet_name="Label", engine="openpyxl", usecols=["No.", "Your label"])
    s = t.dropna(subset=["Your label"]).set_index("No.")["Your label"].astype(str).str.strip()
    if s.index.has_duplicates or not s.isin(LABELS).all():
        raise ValueError(f"{path.name}: every label must be one of {LABELS} and every No. must appear once")
    return s


def estimate(key: pd.DataFrame, labels: pd.Series, sizes: dict[str, int], draws: int = 20000, seed: int = 42) -> dict[str, Any]:
    """``key``: columns No., stratum. ``sizes``: comments per stratum in the whole snapshot."""
    t = key.assign(label=key["No."].map(labels)).dropna(subset=["label"])
    used = t[t["label"] != UNSURE]
    rng = np.random.default_rng(seed)
    point, sims, rows = {}, {}, []
    for name, g in used.groupby("stratum"):
        fake, n = int((g["label"] == FAKE).sum()), len(g)
        point[name] = fake / n
        sims[name] = np.full(draws, fake / n) if n == sizes[name] else rng.beta(fake + 0.5, n - fake + 0.5, draws)
        rows.append({"stratum": name, "comments": sizes[name], "labelled": n, "fake": fake, "share_fake": fake / n,
                     "ci_low": float(np.percentile(sims[name], 2.5)), "ci_high": float(np.percentile(sims[name], 97.5))})
    flagged = [s for s in sizes if s != UNFLAGGED and sizes[s] > 0]
    missing = [s for s in [*flagged, UNFLAGGED] if s not in point]
    if missing:
        raise ValueError(f"no usable labels yet for: {', '.join(missing)}")

    def combine(p):
        hit, total = sum(sizes[s] * p[s] for s in flagged), sum(sizes[s] for s in flagged)
        fakes = hit + sizes[UNFLAGGED] * p[UNFLAGGED]
        with np.errstate(divide="ignore", invalid="ignore"):
            return {"precision": hit / total, "missed_share": p[UNFLAGGED], "recall": np.divide(hit, fakes)}

    values, spread = combine({k: np.float64(v) for k, v in point.items()}), combine(sims)
    out = {m: {"value": None if np.isnan(values[m]) else float(values[m]),
               "ci_low": float(np.nanpercentile(spread[m], 2.5)), "ci_high": float(np.nanpercentile(spread[m], 97.5))}
           for m in values}
    return {**out, "labelled": int(len(t)), "not_sure": int((t["label"] == UNSURE).sum()),
            "unlabelled": int(len(key) - len(t)), "strata": rows}


def agreement(first: pd.Series, second: pd.Series) -> dict[str, Any]:
    """Cohen's kappa of two labellers over the rows that both decided."""
    from sklearn.metrics import cohen_kappa_score

    both = pd.concat([first.rename("a"), second.rename("b")], axis=1).dropna()
    both = both[(both != UNSURE).all(axis=1)]
    if both.empty:
        raise ValueError("the two files have no row that both labellers decided")
    kappa = cohen_kappa_score(both["a"], both["b"]) if both.stack().nunique() > 1 else float("nan")
    return {"rows": len(both), "same_label": float((both["a"] == both["b"]).mean()), "kappa": float(kappa)}


def make(snapshot_id: str, *, seed: int = 42) -> Path:
    target = store.experiment_dir(snapshot_id, KIND, "sample")
    if (target / WORKBOOK).exists():
        raise FileExistsError(f"{target / WORKBOOK} already exists and may hold labels; it is never overwritten")
    frames = rb.read_frames(snapshot_id)
    comments = frames["comments"].reset_index(drop=True)
    stratum = strata(comments)
    sample = draw(stratum, seed=seed)
    target.mkdir(parents=True, exist_ok=True)
    key = pd.DataFrame({"No.": range(1, len(sample) + 1), "comment_id": comments.loc[sample, "comment_id"].to_numpy(),
                        "stratum": stratum[sample].to_numpy()})
    key.to_parquet(target / KEY, index=False)
    (target / META).write_text(json.dumps({"snapshot_id": snapshot_id, "seed": seed, "filter": asdict(mf.FilterConfig()),
                                           "sizes": {k: int(v) for k, v in stratum.value_counts().items()}}, indent=2) + "\n",
                               encoding="utf-8")
    write_workbook(sheet(comments, sample, frames["channels"], frames["videos"]), target / WORKBOOK)
    return target / WORKBOOK


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="filter_labels", description="Hand-labelled accuracy of the manipulation filter.")
    ap.add_argument("action", choices=["make", "score"])
    ap.add_argument("--snapshot", help="research snapshot id (default: latest)")
    ap.add_argument("--second", type=Path, help="a second person's workbook, for agreement")
    args = ap.parse_args(argv)
    try:
        sid = args.snapshot or snapshots.latest_research_snapshot().snapshot_id
        if args.action == "make":
            print(f"Workbook to label: {make(sid)}")
            return 0
        folder = store.experiment_dir(sid, KIND, "sample")
        labels = read_labels(folder / WORKBOOK)
        r = estimate(pd.read_parquet(folder / KEY), labels, json.loads((folder / META).read_text(encoding="utf-8"))["sizes"])
        both = agreement(labels, read_labels(args.second)) if args.second else None
    except (ValueError, OSError, snapshots.SnapshotNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Filter accuracy on {sid}: {r['labelled']} labelled, {r['not_sure']} not sure, {r['unlabelled']} still empty")
    for m in ("precision", "missed_share", "recall"):
        v = r[m]
        print(f"  {m}: {'undefined' if v['value'] is None else format(v['value'], '.1%')} "
              f"(95 % interval {v['ci_low']:.1%} to {v['ci_high']:.1%})")
    print(pd.DataFrame(r["strata"]).round(3).to_string(index=False))
    if both:
        print(f"  two labellers: {both['rows']} shared rows, same label {both['same_label']:.1%}, kappa {both['kappa']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
