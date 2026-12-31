"""backend/services/component_1/text_style.py against research text_features.py, on invented text only.

TEST DATA (synthetic): invented titles and descriptions in Sinhala, Tamil, English and mixed text, with emoji,
joiners, variation selectors, decomposed letters, chapters, links, hashtags, line ends and empty text, written
with \\u escapes so that no editor can change them, plus seeded random strings from the same characters. No real
title, description or tag is read. The same invented text, with its values, is the case file of the browser copy
(frontend/tests/c1_text_style_cases.json, written by fixture_cases()).
"""
import ast
import importlib.util
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STYLE_PATH = ROOT / "backend/services/component_1/text_style.py"
style = load("c1_text_style_for_test", STYLE_PATH)
research = load("c1_text_features_for_parity", ROOT / "research/component_1/preprocessing/text_features.py")

SINHALA = "\u0dc1\u0dca\u200d\u0dbb\u0dd3 \u0dbd\u0d82\u0d9a\u0dcf \u0db4\u0dd4\u0dc0\u0dad\u0dca"  # with a zero-width joiner
SINHALA_DIGITS = "\u0dbd\u0d82\u0d9a\u0dcf \u0de7\u0de8"  # Sinhala lith digits are decimal
TAMIL = "\u0ba4\u0bae\u0bbf\u0bb4\u0bcd \u0b9a\u0bc6\u0baf\u0bcd\u0ba4\u0bbf"
ENGLISH = "Invented EVENING update? Yes!! #a-b | c:d"
MIXED = ("Live \U0001F534 \u0dc3\u0dd2\u0d82\u0dc4\u0dbd \u2764\ufe0f \U0001F468\u200d\U0001F469\u200d\U0001F467 | 10:30 "
         "\u0ba4\u0bae\u0bbf\u0bb4\u0bcd")  # a variation selector, a joined emoji and three scripts
DECOMPOSED = "Cafe\u0301 \u00c0 \u00d7 \u00f7 \u0100bc"  # NFC joins e + accent; x and / signs are not Latin
TITLES = ["", " ", "\u200d", "\ufe0f", SINHALA, SINHALA_DIGITS, TAMIL, ENGLISH, MIXED, DECOMPOSED, "1234", "???!!!",
          "#one#two # three", "a|b-c:d", "UPPER lower", "\u2b50\u2600\u27bf\U0001FAFF\U0001F000", "x" * 100,
          "\u0dc3\u0dd2\u0d82\u0dc4\u0dbd\u3000\u00a0Latin", "tab\tseparated\nline"]
DESCRIPTIONS = [
    "", "   ", "\n\n", " \r\n\t ", "One line", "Two\nlines", "Windows\r\nline\r\nends", "Old Mac\rends",
    "00:00 Start\n05:30 Next\n1:02:03 Last",  "  (0:00) In brackets", "[12:30] Square", "Not 123:45 a chapter",
    "Text 0:00 mid line", "12:345 too many digits", "https://example.org/a http://example.org/b www.example.org",
    "Link at end https://example.org/x\n#tag1 #tag2 #", "#a#b #c", SINHALA + "\n" + TAMIL + "\n" + MIXED,
    "\u0dc0\u0dd2\u0dc3\u0dca\u0dad\u0dbb\u0dba\n00:00 \u0d86\u0dbb\u0db8\u0dca\u0db7\u0dba\nwww.example.org/\u0dc1\u0dca\u200d\u0dbb\u0dd3",
    DECOMPOSED * 3, "x" * 5000,
]


def same(a, b):
    return (isinstance(a, float) and math.isnan(a) and isinstance(b, float) and math.isnan(b)) or a == b


def research_values(title, description, tags):
    return research.video_features(title, description, [f"tag{i}" for i in range(tags)])


class ParityTests(unittest.TestCase):
    def assertSameFeatures(self, title, description, tags):
        mine, theirs = style.features(title, description, tags), research_values(title, description, tags)
        self.assertEqual(list(mine), list(research.FEATURE_COLUMNS))
        for name in research.FEATURE_COLUMNS:
            self.assertTrue(same(mine[name], float(theirs[name])), f"{name} differs")  # no text in the message

    def test_the_same_20_features_in_the_same_order(self):
        self.assertEqual(style.FEATURE_COLUMNS, research.FEATURE_COLUMNS)
        self.assertEqual(list(style.LABELS), list(research.FEATURE_COLUMNS))

    def test_every_invented_title_and_description(self):
        for i, title in enumerate(TITLES):
            for j, description in enumerate(DESCRIPTIONS):
                with self.subTest(title=i, description=j):
                    self.assertSameFeatures(title, description, (i + j) % 4)

    def test_seeded_random_strings_from_the_same_characters(self):
        pool = list(set("".join(TITLES + DESCRIPTIONS))) + ["\r\n", "\r", ":", "0", "9", " ", "\n", "#", "www.", "https://"]
        rng = random.Random(334)
        for k in range(1500):
            title = "".join(rng.choice(pool) for _ in range(rng.randrange(0, 40)))
            description = "".join(rng.choice(pool) for _ in range(rng.randrange(0, 200)))
            with self.subTest(case=k):
                self.assertSameFeatures(title, description, rng.randrange(0, 60))

    def test_the_character_classes_agree_on_every_code_point_used(self):
        for name in ("is_sinhala", "is_tamil", "is_latin", "is_emoji", "is_counted"):
            mine, theirs = getattr(style, name), getattr(research, name)
            for cp in [*range(0, 0x3000), *range(0x1F000, 0x1FB00), 0xFE0E, 0xFE0F]:
                if mine(chr(cp)) != theirs(chr(cp)):
                    self.fail(f"{name} differs at U+{cp:04X}")

    def test_a_planned_video_always_has_its_text(self):
        values = style.features("", "", 0)
        self.assertEqual(values["text_missing"], 0.0)
        self.assertEqual((values["description_is_empty"], values["description_lines"], values["tag_count"]), (1.0, 0.0, 0.0))
        self.assertTrue(math.isnan(values["title_sinhala_share"]))  # nothing to count, as in the training data
        self.assertTrue(all(isinstance(v, float) for v in values.values()))


FRONTEND_CASES = ROOT / "frontend/tests/c1_text_style_cases.json"


def fixture_cases():
    """The invented titles and descriptions above (the 5,000-character one shortened) and seeded random strings from
    the same characters, with their values from text_style.py; null where a share has nothing to count. Written to
    FRONTEND_CASES, which frontend/tests/component1.test.tsx checks the browser copy (textStyle.ts) against."""
    pool = sorted(set("".join(TITLES + DESCRIPTIONS))) + ["\r\n", "\r", ":", "0", "9", " ", "\n", "#", "www.", "https://", "\u2028", "\x85"]
    rng = random.Random(2026)
    titles = [*TITLES, *("".join(rng.choice(pool) for _ in range(rng.randrange(0, 40))) for _ in range(150))]
    descriptions = [*(d[:300] for d in DESCRIPTIONS), "Para\u2028 0:30 after a line separator", "a\x1cb\x85c 1:00",
                    *("".join(rng.choice(pool) for _ in range(rng.randrange(0, 120))) for _ in range(150))]
    shown = lambda values: {k: None if math.isnan(v) else v for k, v in values.items()}
    return {"titles": [{"text": x, "features": shown({k: float(v) for k, v in style.title_features(x).items()})} for x in titles],
            "descriptions": [{"text": x, "features": shown({k: float(v) for k, v in style.description_features(x).items()})}
                             for x in descriptions]}


class FrontendCopyTests(unittest.TestCase):
    """The case file of the browser copy (frontend textStyle.ts) holds exactly the values of text_style.py."""
    def test_the_frontend_case_file_has_the_python_values(self):
        import json
        self.assertEqual(json.loads(FRONTEND_CASES.read_text(encoding="utf-8")), fixture_cases())


TYPICAL = {name: float(i) for i, name in enumerate(style.FEATURE_COLUMNS)} | {"title_tamil_share": None, "tag_count": 11.5}


class BlankFieldTests(unittest.TestCase):
    """A blank field takes the channel's typical values for its group; only filled fields use the text."""
    def test_each_blank_field_takes_its_group_of_medians(self):
        title, description = "Invented title?", "Invented\n00:00 Start"
        full = style.features(title, description, 4)
        for blank_title, blank_description, blank_tags in [(t, d, g) for t in (0, 1) for d in (0, 1) for g in (0, 1)]:
            got = style.features(None if blank_title else title, None if blank_description else description,
                                 None if blank_tags else 4, TYPICAL)
            for group, blank in (("title", blank_title), ("description", blank_description), ("tags", blank_tags)):
                for name in style.GROUPS[group][1]:
                    with self.subTest(name=name, blank=blank):
                        expected = (math.nan if TYPICAL[name] is None else TYPICAL[name]) if blank else full[name]
                        self.assertTrue(same(got[name], expected))
            self.assertEqual(got["text_missing"], 0.0)  # never the channel's median: a planned video has its text

    def test_a_blank_field_needs_the_typical_values_and_blank_means_white_space_only(self):
        with self.assertRaises(ValueError):
            style.features(None, "x", 1)
        self.assertTrue(style.blank("") and style.blank(" \n\t\u3000"))
        self.assertFalse(style.blank("\u200d") or style.blank("."))  # a joiner or a dot is text

    def test_reasons_of_blank_fields_say_the_typical_value_was_used(self):
        values = style.features(None, None, None, TYPICAL)
        pushes = dict.fromkeys(style.FEATURE_COLUMNS, 0.0) | {"title_chars": 0.3, "description_lines": -0.2, "tag_count": 0.1}
        got = {r["reason"]: r for r in style.reasons(values, pushes, frozenset({"title", "description", "tags"}))}
        self.assertTrue(all(r["typical"] for r in got.values()))
        self.assertEqual(got["title"]["text"], "The channel's typical title style, used for the blank field, raised the run 5 "
                                               "estimate; the largest part: title length (characters).")
        self.assertEqual(got["description"]["text"], "The channel's typical description style, used for the blank field, "
                                                     "lowered the run 5 estimate; the largest part: description lines.")
        self.assertEqual(got["tags"]["text"], "The channel's typical number of tags (about 12 tags), used for the blank "
                                              "field, raised the run 5 estimate.")
        mixed = {r["reason"]: r for r in style.reasons(style.features("Invented", None, 3, TYPICAL), pushes, frozenset({"description"}))}
        self.assertEqual({k: r["typical"] for k, r in mixed.items()}, {"title": False, "description": True, "tags": False})
        self.assertEqual(mixed["tags"]["text"], "Having 3 tags raised the run 5 estimate.")


class StandardLibraryTests(unittest.TestCase):
    def test_only_the_standard_library_is_imported(self):
        imported = set()
        for node in ast.walk(ast.parse(STYLE_PATH.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertTrue(imported)
        self.assertEqual(imported - set(sys.stdlib_module_names) - {"__future__"}, set())

    def test_nothing_is_logged_printed_or_written(self):
        text = STYLE_PATH.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"\b(logging|logger|print|open|write_text|write_bytes)\b\(?")


class ReasonTests(unittest.TestCase):
    PUSHES = dict.fromkeys(style.FEATURE_COLUMNS, 0.0) | {"title_sinhala_share": 0.4, "title_chars": -0.1,
                                                          "description_chars": -0.35, "tag_count": 0.05, "text_missing": 9.0}

    def test_three_groups_strongest_first_in_counts_only(self):
        title, description = SINHALA + " invented", "Invented line\nhttps://example.org/a"
        values = style.features(title, description, 7)
        got = style.reasons(values, self.PUSHES)
        self.assertEqual([r["reason"] for r in got], ["description", "title", "tags"])
        self.assertEqual([r["push"] for r in got], [-0.35, 0.3, 0.05])  # text_missing is never a reason
        self.assertEqual([r["label"] for r in got], ["Description style", "Title style", "Number of tags"])
        self.assertEqual(got[1]["text"], "The title's style (25 characters, 4 words) raised the run 5 estimate; "
                                         "the largest part: share of Sinhala letters in the title.")
        self.assertEqual(got[0]["text"], "The description's style (35 characters, 2 lines, 1 link) lowered the run 5 "
                                         "estimate; the largest part: description length (characters).")
        self.assertEqual(got[2]["text"], "Having 7 tags raised the run 5 estimate.")
        joined = " ".join(r["text"] for r in got)
        for part in ("invented", "Invented", "example", SINHALA[:3], "https"):
            self.assertNotIn(part, joined)

    def test_empty_fields_and_groups_without_a_push(self):
        values = style.features("", "", 0)
        pushes = dict.fromkeys(style.FEATURE_COLUMNS, 0.0) | {"title_chars": 0.2, "description_is_empty": -0.1, "tag_count": 0.3}
        texts = {r["reason"]: r["text"] for r in style.reasons(values, pushes)}
        self.assertEqual(texts["title"], "An empty title raised the run 5 estimate; the largest part: title length (characters).")
        self.assertEqual(texts["description"], "An empty description lowered the run 5 estimate; the largest part: empty description.")
        self.assertEqual(texts["tags"], "Having no tags raised the run 5 estimate.")
        self.assertEqual(style.reasons(values, dict.fromkeys(style.FEATURE_COLUMNS, 0.0)), [])
        one = {r["reason"]: r["text"] for r in style.reasons(style.features("a", "b", 1), pushes)}
        self.assertIn("(1 character, 1 word)", one["title"])
        self.assertIn("(1 character, 1 line, 0 links)", one["description"])
        self.assertEqual(one["tags"], "Having 1 tag raised the run 5 estimate.")


if __name__ == "__main__":
    unittest.main()
