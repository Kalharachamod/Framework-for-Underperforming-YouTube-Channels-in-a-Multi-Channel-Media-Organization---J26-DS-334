"""The 20 text-style features of run 5 for one planned video, standard library only.

A copy of research/component_1/preprocessing/text_features.py (title_features, description_features and
video_features), which the backend cannot load because it needs pandas and pyarrow.
tests/component_1/test_c1_text_style.py checks that both give the same values.

The features describe the form of a title and description and the number of tags: length, punctuation, scripts,
emoji, separators, hashtags, links and counts. No words, topics or meaning. Nothing here logs, stores or returns a
title or description, and no message quotes one; reason texts hold counts only.

A planned video always has its text (text_missing 0). A field the planner leaves blank takes the channel's typical
values, like the gap: the medians of its group's features over the channel's training videos, exported in
plan.json. Only the fields the planner fills are computed from the text.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Mapping

NaN = math.nan

FEATURE_COLUMNS = (
    "title_chars", "title_words", "title_has_digit", "title_question_count", "title_exclamation_count",
    "title_emoji_count", "title_upper_share_latin", "title_sinhala_share", "title_latin_share",
    "title_tamil_share", "title_separator_count", "title_hashtag_count",
    "description_chars", "description_lines", "description_url_count", "description_hashtag_count",
    "description_has_timestamps", "description_is_empty",
    "tag_count", "text_missing",
)
# Words for each feature, also used by the export for the run 5 SHAP table.
LABELS = {
    "title_chars": "Title length (characters)", "title_words": "Title length (words)", "title_has_digit": "Title has a digit",
    "title_question_count": "Question marks in the title", "title_exclamation_count": "Exclamation marks in the title",
    "title_emoji_count": "Emoji in the title", "title_upper_share_latin": "Share of capital letters in the title",
    "title_sinhala_share": "Share of Sinhala letters in the title", "title_latin_share": "Share of Latin letters in the title",
    "title_tamil_share": "Share of Tamil letters in the title", "title_separator_count": "Separators (| - :) in the title",
    "title_hashtag_count": "Hashtags in the title", "description_chars": "Description length (characters)",
    "description_lines": "Description lines", "description_url_count": "Links in the description",
    "description_hashtag_count": "Hashtags in the description", "description_has_timestamps": "Chapter times in the description",
    "description_is_empty": "Empty description", "tag_count": "Number of tags", "text_missing": "Text not available",
}
# Reasons of a run 5 plan estimate. text_missing is 0 for every planned video, so it is no reason.
GROUPS: dict[str, tuple[str, tuple[str, ...]]] = {
    "title": ("Title style", FEATURE_COLUMNS[:12]),
    "description": ("Description style", FEATURE_COLUMNS[12:18]),
    "tags": ("Number of tags", ("tag_count",)),
}

_NOT_COUNTED = {"\u200c", "\u200d", "\ufe0e", "\ufe0f"}  # zero-width (non-)joiner, variation selectors
_SEPARATORS = {"|", "-", ":"}
_HASHTAG = re.compile(r"#[^\s#]+")
_URL = re.compile(r"(?:https?://|www\.)\S+")
# A line that starts (after spaces, optionally inside ( or [) with m:ss, mm:ss or h:mm:ss.
_TIMESTAMP_LINE = re.compile(r"^[^\S\n]*[(\[]?[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?(?![0-9])", re.MULTILINE)


def normalize(text: str) -> str:
    """NFC, then "\\r\\n" and "\\r" become "\\n"."""
    return unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")


def is_sinhala(ch: str) -> bool:
    return 0x0D80 <= ord(ch) <= 0x0DFF


def is_tamil(ch: str) -> bool:
    return 0x0B80 <= ord(ch) <= 0x0BFF


def is_latin(ch: str) -> bool:
    cp = ord(ch)
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z") or (0x00C0 <= cp <= 0x024F and cp not in (0x00D7, 0x00F7))


def is_emoji(ch: str) -> bool:
    cp = ord(ch)
    return 0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF or 0x2B00 <= cp <= 0x2BFF


def is_counted(ch: str) -> bool:
    return not ch.isspace() and ch not in _NOT_COUNTED


def _share(part: int, whole: int) -> float:
    return part / whole if whole else NaN


def title_features(title: str) -> dict[str, float]:
    t = normalize(title)
    counted = [ch for ch in t if is_counted(ch)]
    ascii_letters = [ch for ch in t if ("A" <= ch <= "Z") or ("a" <= ch <= "z")]
    return {
        "title_chars": len(t),
        "title_words": len(t.split()),
        "title_has_digit": int(any(ch.isdecimal() for ch in t)),
        "title_question_count": t.count("?"),
        "title_exclamation_count": t.count("!"),
        "title_emoji_count": sum(is_emoji(ch) for ch in t),
        "title_upper_share_latin": _share(sum("A" <= ch <= "Z" for ch in ascii_letters), len(ascii_letters)),
        "title_sinhala_share": _share(sum(is_sinhala(ch) for ch in counted), len(counted)),
        "title_latin_share": _share(sum(is_latin(ch) for ch in counted), len(counted)),
        "title_tamil_share": _share(sum(is_tamil(ch) for ch in counted), len(counted)),
        "title_separator_count": sum(ch in _SEPARATORS for ch in t),
        "title_hashtag_count": len(_HASHTAG.findall(t)),
    }


def description_features(description: str) -> dict[str, float]:
    d = normalize(description)
    empty = not d.strip()
    return {
        "description_chars": len(d),
        "description_lines": 0 if empty else d.count("\n") + 1,
        "description_url_count": len(_URL.findall(d)),
        "description_hashtag_count": len(_HASHTAG.findall(d)),
        "description_has_timestamps": int(bool(_TIMESTAMP_LINE.search(d))),
        "description_is_empty": int(empty),
    }


def features(title: str | None, description: str | None, tag_count: int | None,
             typical: Mapping[str, float | None] | None = None) -> dict[str, float]:
    """The 20 features of one planned video, in FEATURE_COLUMNS order. NaN where a share has nothing to count.
    A field that is None (left blank) takes the channel's typical values for its group: its median over the
    channel's training videos (`typical`, from plan.json; None there is NaN). Only filled fields use the text."""
    def median(group: str) -> dict[str, float]:
        if typical is None:
            raise ValueError("a blank field needs the channel's typical values")
        return {c: NaN if typical[c] is None else typical[c] for c in GROUPS[group][1]}

    values = {**(title_features(title) if title is not None else median("title")),
              **(description_features(description) if description is not None else median("description")),
              **({"tag_count": tag_count} if tag_count is not None else median("tags")), "text_missing": 0}
    return {name: float(values[name]) for name in FEATURE_COLUMNS}


def blank(text: str) -> bool:
    """A title or description with nothing but white space counts as left blank."""
    return not text.strip()


# Reasons ----------------------------------------------------------------------------------------

def _count(n: float, one: str, many: str) -> str:
    n = int(n)
    return f"{n:,} {one if n == 1 else many}"


def subject(group: str, values: Mapping[str, float], typical: bool = False) -> str:
    """What the group was for this plan, in counts only: never any part of the text. A blank field says that
    the channel's typical value was used."""
    if typical:
        if group == "tags":
            n = values["tag_count"]
            return ("The channel's typical number of tags" if math.isnan(n) else
                    f"The channel's typical number of tags (about {_count(round(n), 'tag', 'tags')}), used for the blank field,")
        return f"The channel's typical {group} style, used for the blank field,"
    if group == "title":
        if not values["title_chars"]:
            return "An empty title"
        return (f"The title's style ({_count(values['title_chars'], 'character', 'characters')}, "
                f"{_count(values['title_words'], 'word', 'words')})")
    if group == "description":
        if values["description_is_empty"]:
            return "An empty description"
        return (f"The description's style ({_count(values['description_chars'], 'character', 'characters')}, "
                f"{_count(values['description_lines'], 'line', 'lines')}, "
                f"{_count(values['description_url_count'], 'link', 'links')})")
    n = values["tag_count"]
    return "Having no tags" if not n else f"Having {_count(n, 'tag', 'tags')}"


def reasons(values: Mapping[str, float], pushes: Mapping[str, float], typical: frozenset[str] = frozenset()) -> list[dict]:
    """The text groups of one run 5 estimate, strongest first; pushes are SHAP values (log-odds) per feature.
    For the title and description the text also names the feature with the largest push in that group.
    `typical`: the groups left blank, which used the channel's typical values."""
    found = []
    for group, (label, columns) in GROUPS.items():
        push = sum(pushes[c] for c in columns)
        if not push:
            continue
        text = f"{subject(group, values, group in typical)} {'raised' if push > 0 else 'lowered'} the run 5 estimate"
        if len(columns) > 1:
            largest = LABELS[max(columns, key=lambda c: abs(pushes[c]))]
            text += f"; the largest part: {largest[0].lower()}{largest[1:]}"
        found.append((abs(push), {"reason": group, "label": label, "push": round(push, 3), "typical": group in typical,
                                  "text": text + "."}))
    return [reason for _, reason in sorted(found, key=lambda f: -f[0])]
