"""Tests for the manipulation filter. TEST DATA: invented comments and account names."""

import pandas as pd
import pytest

from research.component_3.preprocessing import manipulation_filter as mf

T0 = pd.Timestamp("2026-11-01T10:00:00Z")


def frame(rows):
    """rows: (account, channel, video, seconds after T0, text[, parent])."""
    return pd.DataFrame([{
        "comment_id": f"k{i}", "author_channel_id": r[0], "channel_id": r[1], "video_id": r[2],
        "published_at": T0 + pd.Timedelta(seconds=r[3]), "comment_text": r[4],
        "parent_comment_id": r[5] if len(r) > 5 else None} for i, r in enumerate(rows)])


def flagged(df, rule):
    return df.index[mf.flag_comments(df)[rule]].tolist()


def test_normalise_keeps_sinhala_and_tamil_vowel_signs():
    assert mf.normalise("කි කා!!") == "කි කා"
    assert mf.normalise("කි") != mf.normalise("කා")
    assert mf.normalise("நீ") != mf.normalise("நா")
    assert mf.normalise("  Hello,   WORLD 😀") == "hello world"
    assert mf.normalise("😀😀") == "" and mf.normalise(None) == ""


@pytest.mark.parametrize("text,spam", [
    ("buy now https://cheap.example/x", True), ("join t.me/somegroup", True), ("www.shop.example", True),
    ("see https://www.youtube.com/watch?v=1", False), ("https://youtu.be/abc", False),
    ("https://youtube.com.evil.example/x", True), ("no link here", False), (None, False)])
def test_spam_links(text, spam):
    assert mf.has_spam_link(text) is spam


def test_repeated_text_keeps_the_first_and_ignores_short_texts():
    df = frame([("a", "A", "v1", 5000, "vote for our singer"), ("a", "B", "v2", 0, "Vote for our singer!"),
                ("b", "A", "v1", 9000, "vote for our singer"), ("c", "A", "v1", 0, "wow"), ("c", "A", "v1", 7000, "wow")])
    assert flagged(df, "repeated_text") == [0]       # the later one; another account and "wow" are untouched


def test_burst_needs_three_fast_comments_and_keeps_the_first():
    df = frame([("a", "A", "v1", 0, "x"), ("a", "A", "v1", 5, "y"), ("a", "A", "v1", 9, "z"), ("a", "A", "v1", 500, "w"),
                ("b", "A", "v1", 0, "x"), ("b", "A", "v1", 5, "y")])
    assert flagged(df, "burst") == [1, 2]


def test_coordinated_text_needs_three_accounts_within_the_window():
    text = "please subscribe to this amazing channel today friends"
    df = frame([("a", "A", "v1", 0, text), ("b", "A", "v1", 300, text + " 1"), ("c", "B", "v2", 900, text + " 2"),
                ("d", "B", "v2", 1000, "the singer performed beautifully in the final round")])
    assert flagged(df, "coordinated_text") == [0, 1, 2]
    assert flagged(df.iloc[[0, 1, 3]], "coordinated_text") == []
    far = df.assign(published_at=[T0 + pd.Timedelta(days=3 * i) for i in range(4)])
    assert flagged(far, "coordinated_text") == []


def test_synchronised_accounts_need_two_channels():
    texts = iter(f"t{i}" for i in range(99))
    both = [(w, c, v, s + i * 20, next(texts)) for c, v, s in (("A", "v1", 0), ("B", "v2", 9000)) for i, w in enumerate("abc")]
    df = frame(both + [("z", "A", "v1", 30, "bystander")])
    assert flagged(df, "synchronised") == [0, 1, 2, 3, 4, 5]
    assert flagged(frame(both[:3]), "synchronised") == []


def test_same_videos_ignores_text_and_time_but_needs_three_accounts_on_two_channels():
    day = 86400
    group = [(w, c, v, (7 * i + j) * day, f"own words {w}{v}") for i, w in enumerate("abc")
             for j, (c, v) in enumerate((("A", "v1"), ("B", "v2")))]
    fan = [("fan", c, v, n * day, f"fan {v}") for n, (c, v) in enumerate((("A", "v1"), ("A", "v3"), ("A", "v4"), ("B", "v5")))]
    df = frame(group + fan)
    assert flagged(df, "same_videos") == [0, 1, 2, 3, 4, 5]          # weeks apart, different text; the fan stays
    assert mf.flag_comments(df)[[r for r in mf.RULES if r != "same_videos"]].to_numpy().sum() == 0
    assert flagged(frame(group[:4] + fan), "same_videos") == []       # two accounts are not enough
    one_channel = [(w, "A", v, s, t) for w, _, v, s, t in group]
    assert flagged(frame(one_channel + fan), "same_videos") == []     # cannot create a bridge


def test_clean_detaches_replies_and_does_not_change_its_input():
    df = frame([("a", "A", "v1", 0, "buy https://x.example"), ("b", "A", "v1", 50, "no thanks", "k0")])
    before = df.copy(deep=True)
    kept, meta = mf.clean(df)
    pd.testing.assert_frame_equal(df, before)
    assert kept["author_channel_id"].tolist() == ["b"] and kept["parent_comment_id"].isna().all()
    assert meta["comments_removed"] == 1 and meta["commenters_removed"] == 1 and meta["replies_detached"] == 1


def test_ordinary_comments_empty_input_and_missing_commenters():
    df = frame([("a", "A", "v1", 0, "lovely song"), (None, "A", "v1", 1, "nice"), ("b", "B", "v2", 90000, "good news")])
    assert not mf.flag_comments(df)["flagged"].any()
    kept, meta = mf.clean(df.iloc[:0])
    assert kept.empty and meta["comments_removed"] == 0
