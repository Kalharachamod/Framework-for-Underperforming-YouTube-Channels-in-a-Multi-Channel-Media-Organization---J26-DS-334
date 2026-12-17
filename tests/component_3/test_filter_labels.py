"""Tests for the hand-label sample of the manipulation filter. TEST DATA: invented comments and labels."""

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from research.component_3.evaluation import filter_labels as fl

T0 = pd.Timestamp("2026-11-01T10:00:00Z")


@pytest.fixture
def comments():
    rows = [("x", "=HYPERLINK(1) https://x.example", 0), ("y", "the same long words", 0), ("y", "the same long words", 999)]
    rows += [(f"p{i}", f"ordinary words {i}", 5000 * i) for i in range(20)]
    return pd.DataFrame([{"comment_id": f"k{i}", "author_channel_id": a, "channel_id": "A", "video_id": "v1",
                          "comment_text": t, "published_at": T0 + pd.Timedelta(seconds=s), "parent_comment_id": None}
                         for i, (a, t, s) in enumerate(rows)])


def test_workbook_is_blind_and_treats_comments_as_text(comments, tmp_path):
    stratum = fl.strata(comments)
    assert stratum[[0, 1, 2]].tolist() == ["link_spam", fl.UNFLAGGED, "repeated_text"]
    sample = fl.draw(stratum)
    assert sorted(sample) == list(range(23)) and list(sample) == list(fl.draw(stratum))
    table = fl.sheet(comments, sample, pd.DataFrame({"channel_id": ["A"], "channel_name": ["Channel A"]}),
                     pd.DataFrame({"video_id": ["v1"], "title": ["Video"]}))
    path = tmp_path / "w.xlsx"
    fl.write_workbook(table, path)
    ws = load_workbook(path)["Label"]
    cells = [c for row in ws.iter_rows(min_row=2) for c in row if c.value is not None]
    assert all(c.data_type != "f" for c in cells)
    text = " ".join(str(c.value) for c in cells)
    assert not any(w in text for w in (*fl.PRIORITY, fl.UNFLAGGED, "k0"))     # no rule, no comment id
    assert "999 s" not in text and "17 min" in text
    assert fl.read_labels(path).empty


def test_labels_are_read_and_checked(comments, tmp_path):
    path = tmp_path / "w.xlsx"
    fl.write_workbook(pd.DataFrame([[i, "t", lab, *[None] * 7] for i, lab in ((1, fl.FAKE), (2, None), (3, fl.GENUINE))],
                                   columns=fl.COLUMNS), path)
    assert fl.read_labels(path).to_dict() == {1: fl.FAKE, 3: fl.GENUINE}
    fl.write_workbook(pd.DataFrame([[1, "t", "maybe", *[None] * 7]], columns=fl.COLUMNS), path)
    with pytest.raises(ValueError):
        fl.read_labels(path)


def test_estimate_weights_strata_by_their_real_size():
    key = pd.DataFrame({"No.": range(1, 31), "stratum": ["burst"] * 10 + ["link_spam"] * 10 + [fl.UNFLAGGED] * 10})
    labels = pd.Series([fl.FAKE] * 10 + [fl.GENUINE] * 10 + [fl.FAKE] + [fl.GENUINE] * 8 + [fl.UNSURE], index=range(1, 31))
    sizes = {"burst": 300, "link_spam": 100, fl.UNFLAGGED: 900}
    r = fl.estimate(key, labels, sizes)
    assert r["precision"]["value"] == pytest.approx(0.75)
    assert r["missed_share"]["value"] == pytest.approx(1 / 9)
    assert r["recall"]["value"] == pytest.approx(300 / 400)
    assert all(r[m]["ci_low"] < r[m]["value"] < r[m]["ci_high"] for m in ("precision", "missed_share", "recall"))
    assert (r["labelled"], r["not_sure"], r["unlabelled"]) == (30, 1, 0)
    with pytest.raises(ValueError):
        fl.estimate(key, labels.iloc[:20], sizes)


def test_agreement_of_two_labellers():
    a = pd.Series([fl.FAKE, fl.FAKE, fl.GENUINE, fl.GENUINE, fl.UNSURE], index=range(1, 6))
    b = pd.Series([fl.FAKE, fl.GENUINE, fl.GENUINE, fl.GENUINE, fl.FAKE], index=range(1, 6))
    r = fl.agreement(a, b)
    assert r["rows"] == 4 and r["same_label"] == 0.75 and r["kappa"] == pytest.approx(0.5)
    assert np.isnan(fl.agreement(a[:2], a[:2])["kappa"])
