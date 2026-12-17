"""Tests for the shared-audience significance test. TEST DATA: invented participation matrices."""

import numpy as np
import pandas as pd
import pytest

from research.component_3.evaluation import significance as sg

FAST = sg.SignificanceConfig(samples=199)


def comments(members):
    return pd.DataFrame([(a, c) for c, who in members.items() for a in who], columns=["author_channel_id", "channel_id"])


def planted():
    """A and B share 30 loyal commenters; C and D are equally large, and 30 others pick two channels at random."""
    rng = np.random.default_rng(0)
    m = {c: {f"{c}{i}" for i in range(100)} for c in "ABCD"}
    for i in range(30):
        m["A"].add(f"loyal{i}")
        m["B"].add(f"loyal{i}")
        for c in rng.choice(list("ABCD"), 2, replace=False):
            m[c].add(f"mixed{i}")
    return comments(m)


def test_sweep_preserves_both_degrees_and_changes_the_matrix():
    rng = np.random.default_rng(1)
    m = rng.random((60, 5)) < 0.3
    before = m.copy()
    sg.sweep(m, np.column_stack(np.triu_indices(5, k=1)), rng)
    assert (m.sum(0) == before.sum(0)).all() and (m.sum(1) == before.sum(1)).all() and (m != before).any()


def test_null_model_samples_every_matrix_equally():
    """Three commenters with degrees 2, 1, 1 on two channels of size 2: exactly two matrices exist."""
    m = np.array([[1, 1], [1, 0], [0, 1]], dtype=bool)
    rng, pairs, seen = np.random.default_rng(0), np.array([[0, 1]]), 0
    for _ in range(4000):
        sg.sweep(m, pairs, rng)
        assert m[0].all()
        seen += int(m[1, 0])
    assert seen / 4000 == pytest.approx(0.5, abs=0.03)


def test_planted_pair_is_the_only_significant_one():
    t = sg.test_pairs(planted(), list("ABCD"), FAST)
    assert len(t) == 6
    sig = t[t["significant"]]
    assert list(zip(sig.channel_a, sig.channel_b)) == [("A", "B")]
    assert sig.z_score.iloc[0] > 4 and sig.p_value.iloc[0] == pytest.approx(1 / 200)
    assert t["shared_commenters"].sum() == pytest.approx(t["expected_shared"].sum())   # total overlap is fixed


def test_random_choices_are_not_significant():
    rng = np.random.default_rng(3)
    df = pd.DataFrame([(f"u{i}", c) for i in range(300) for c in rng.choice(list("ABCDE"), 2, replace=False)],
                      columns=["author_channel_id", "channel_id"])
    assert sg.test_pairs(df, list("ABCDE"), FAST)["significant"].sum() == 0


def test_deterministic_and_channels_without_commenters_are_not_tested():
    a, b = (sg.test_pairs(planted(), list("ABCDX"), FAST) for _ in range(2))
    pd.testing.assert_frame_equal(a, b)
    assert "X" not in set(a.channel_a) | set(a.channel_b)
    assert sg.test_pairs(comments({"A": {"u"}}), ["A", "B"], FAST).empty


def test_benjamini_hochberg_known_values():
    assert sg.benjamini_hochberg(np.array([0.01, 0.04, 0.03, 0.5])) == pytest.approx([0.04, 0.16 / 3, 0.16 / 3, 0.5])
