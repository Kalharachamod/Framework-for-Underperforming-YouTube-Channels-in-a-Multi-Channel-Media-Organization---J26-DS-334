"""text_features.py on synthetic text only (docs/component_1_run5_plan.md, "Text-style features").

TEST DATA (synthetic): invented titles, descriptions and tags in Sinhala, Tamil, English and
mixed text, with emoji, joiners, chapters and links, written with \\u escapes so that no
editor can change them. Every expected value is counted by hand from the plan's rules.
The text files and freezes are synthetic and written to a temporary folder; no real text
file, freeze or holdout export is read.
"""
import contextlib
import importlib.util
import io
import json
import math
import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "c1_text_features", ROOT / "research/component_1/preprocessing/text_features.py")
tf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tf)
tb, freeze = tf.text_backfill, tf.freeze

_helpers = importlib.util.spec_from_file_location(
    "c1_text_backfill_test_helpers", ROOT / "tests/component_1/test_c1_text_backfill.py")
helpers = importlib.util.module_from_spec(_helpers)
_helpers.loader.exec_module(helpers)
write_freeze, write_holdout, vid = helpers.write_freeze, helpers.write_holdout, helpers.vid

NaN = math.nan
UTC = timezone.utc

ENGLISH = "Hello WORLD? Yes!! #a-b | c:d"
SINHALA_ZWJ = "\u0dc1\u0dca\u200d\u0dbb\u0dd3 \u0dbd\u0d82\u0d9a\u0dcf 2026"  # with a zero-width joiner
TAMIL = "\u0ba4\u0bae\u0bbf\u0bb4\u0bcd \u0b9a\u0bc6\u0baf\u0bcd\u0ba4\u0bbf"
MIXED_EMOJI = ("Live \U0001F534 \u0dc3\u0dd2\u0d82\u0dc4\u0dbd \u2764\ufe0f "
               "\U0001F468\u200d\U0001F469\u200d\U0001F467 | 10:30")  # a variation selector and a joined emoji
DECOMPOSED = "E\u0301COLE cafe\u0301 2\u00d73"  # NFC composes E + U+0301 and e + U+0301; U+00D7 is not Latin

CHAPTERS = ("Chapters:\r\n0:00 Intro\r\n(1:02:03) Part two\r[12:34] End\nAt 8:30 we start\n"
            "https://example.com/a www.example.org #one #two#three\n#")
CHAPTERS_NORMALIZED = ("Chapters:\n0:00 Intro\n(1:02:03) Part two\n[12:34] End\nAt 8:30 we start\n"
                       "https://example.com/a www.example.org #one #two#three\n#")


def title_expected(chars, words, digit, question, exclamation, emoji, upper, sinhala, latin, tamil, separators,
                   hashtags):
    return dict(zip(tf.FEATURE_COLUMNS[:12], (chars, words, digit, question, exclamation, emoji, upper, sinhala,
                                              latin, tamil, separators, hashtags)))


class Assertions(unittest.TestCase):
    def assert_features(self, got, expected):
        self.assertEqual(set(expected) - set(got), set())
        for name, value in expected.items():
            with self.subTest(feature=name):
                if isinstance(value, float) and math.isnan(value):
                    self.assertTrue(math.isnan(got[name]), f"{name} is {got[name]}, expected NaN")
                else:
                    self.assertAlmostEqual(got[name], value, places=12, msg=name)


class TitleFeatureTests(Assertions):
    def test_english(self):
        self.assert_features(tf.title_features(ENGLISH),
                             title_expected(29, 6, 0, 1, 2, 0, 7 / 17, 0.0, 17 / 24, 0.0, 3, 1))

    def test_sinhala_with_a_joiner(self):
        self.assertEqual(tf.normalize(SINHALA_ZWJ), SINHALA_ZWJ)  # already NFC
        # 15 characters; 13 not whitespace, less 1 joiner = 12 counted; 8 Sinhala and 4 digits
        self.assert_features(tf.title_features(SINHALA_ZWJ),
                             title_expected(15, 3, 1, 0, 0, 0, NaN, 8 / 12, 0.0, 0.0, 0, 0))

    def test_tamil(self):
        self.assertEqual(tf.normalize(TAMIL), TAMIL)  # already NFC
        # 5 + 1 space + 6 = 12 characters; 11 counted, all Tamil
        self.assert_features(tf.title_features(TAMIL),
                             title_expected(12, 2, 0, 0, 0, 0, NaN, 0.0, 0.0, 1.0, 0, 0))

    def test_mixed_text_with_emoji_selector_and_joined_emoji(self):
        # 29 characters, 6 spaces; counted 23 less U+FE0F and two U+200D = 20; emoji: red circle, heart and
        # the three people of the joined sequence = 5; Latin "Live" 4 (1 upper); Sinhala 5; separators | and :
        self.assert_features(tf.title_features(MIXED_EMOJI),
                             title_expected(29, 7, 1, 0, 0, 5, 0.25, 0.25, 0.2, 0.0, 2, 0))

    def test_nfc_and_the_latin_ranges(self):
        self.assertEqual(len(DECOMPOSED), 16)
        # after NFC 14 characters, 12 counted; Latin E-acute C O L E c a f e-acute = 9 (U+00D7 is not);
        # only A-Z and a-z enter the uppercase share: C O L E upper, c a f lower
        self.assert_features(tf.title_features(DECOMPOSED),
                             title_expected(14, 3, 1, 0, 0, 0, 4 / 7, 0.0, 0.75, 0.0, 0, 0))

    def test_empty_and_whitespace_titles(self):
        self.assert_features(tf.title_features(""), title_expected(0, 0, 0, 0, 0, 0, NaN, NaN, NaN, NaN, 0, 0))
        self.assert_features(tf.title_features("   "), title_expected(3, 0, 0, 0, 0, 0, NaN, NaN, NaN, NaN, 0, 0))

    def test_digits_of_any_script_count(self):
        for digit in ("7", "\u0de7", "\u0be7"):  # ASCII, Sinhala Lith digit one, Tamil digit one
            with self.subTest(digit=hex(ord(digit))):
                self.assertEqual(tf.title_features(f"a{digit}b")["title_has_digit"], 1)
        self.assertEqual(tf.title_features("no digits here")["title_has_digit"], 0)

    def test_separators_and_hashtags(self):
        got = tf.title_features("a\u2013b\u2014c - d|e:f ## #x# #\u0dc3\u0dd2 #")
        self.assertEqual(got["title_separator_count"], 3)  # en and em dash do not count
        self.assertEqual(got["title_hashtag_count"], 2)  # "#x" and the Sinhala tag; "##", "#" alone do not


class DescriptionFeatureTests(Assertions):
    def test_chapters_links_hashtags_and_line_ends(self):
        self.assert_features(tf.description_features(CHAPTERS), {
            "description_chars": len(CHAPTERS_NORMALIZED), "description_lines": 7, "description_url_count": 2,
            "description_hashtag_count": 3, "description_has_timestamps": 1, "description_is_empty": 0})

    def test_timestamps_must_start_a_line(self):
        for text, expected in [
            ("Live at 8:30 tonight\nCall 011-2345678", 0),
            ("  [1:02:03] Part one", 1), ("(12:34) Part", 1), ("x\n\t0:00 start", 1), ("59:59", 1),
            ("12:345 not a time", 0), ("123:45 not a time", 0), ("1:2 not a time", 0), ("a 0:00", 0),
        ]:
            with self.subTest(text=text):
                self.assertEqual(tf.description_features(text)["description_has_timestamps"], expected)

    def test_url_pattern_is_the_plans(self):
        got = tf.description_features("http://a.b/c https://d www.e.f HTTP://G.H ftp://i wwwx")
        self.assertEqual(got["description_url_count"], 3)

    def test_empty_and_whitespace_descriptions(self):
        self.assert_features(tf.description_features(""), {
            "description_chars": 0, "description_lines": 0, "description_url_count": 0,
            "description_hashtag_count": 0, "description_has_timestamps": 0, "description_is_empty": 1})
        got = tf.description_features("   \n ")
        self.assertEqual((got["description_chars"], got["description_lines"], got["description_is_empty"]), (5, 0, 1))
        got = tf.description_features("one\n\ntwo\n")
        self.assertEqual((got["description_lines"], got["description_is_empty"]), (4, 0))


class VideoFeatureTests(Assertions):
    def test_one_video_has_all_twenty_features(self):
        got = tf.video_features(ENGLISH, CHAPTERS, ["a", "b", "\u0dc3"])
        self.assertEqual(list(got), list(tf.FEATURE_COLUMNS))
        self.assertEqual((got["tag_count"], got["text_missing"]), (3, 0))
        self.assertEqual(tf.video_features("", "", [])["tag_count"], 0)

    def test_a_video_not_returned_is_nan_with_the_flag(self):
        got = tf.video_features(None, None, None)
        self.assertEqual(got["text_missing"], 1)
        for name in tf.FEATURE_COLUMNS[:-1]:
            self.assertTrue(math.isnan(got[name]), name)

    def test_partly_null_text_is_refused_without_quoting_it(self):
        for args in [(None, "SYNTHETIC", []), ("SYNTHETIC", None, []), ("SYNTHETIC", "SYNTHETIC", None)]:
            with self.subTest(args=args), self.assertRaises(tf.TextError) as caught:
                tf.video_features(*args)
            self.assertNotIn("SYNTHETIC", str(caught.exception))

    def test_columns_are_those_of_the_plan_in_order(self):
        plan = (ROOT / "docs/component_1_run5_plan.md").read_text(encoding="utf-8")
        section = plan.split("### Features (20 new columns)")[1].split("\n- ")[0]
        self.assertEqual(tuple(re.findall(r"^\| `([a-z_]+)` \|", section, re.MULTILINE)), tf.FEATURE_COLUMNS)
        self.assertEqual(len(tf.FEATURE_COLUMNS), 20)


def text_rows():
    return pd.DataFrame({
        "video_id": [vid(0), vid(1), vid(2), vid(3)],
        "title": [ENGLISH, SINHALA_ZWJ, TAMIL, None],
        "description": [CHAPTERS, "", "SYNTHETIC description", None],
        "tags": [["x", "y"], [], ["SYNTHETIC"], None],
    })


class TableTests(Assertions):
    def test_one_row_per_video_in_input_order_with_float_columns(self):
        out = tf.text_features(text_rows())
        self.assertEqual(list(out.columns), ["video_id", *tf.FEATURE_COLUMNS])
        self.assertEqual(out["video_id"].tolist(), [vid(0), vid(1), vid(2), vid(3)])
        self.assertTrue(all(out[c].dtype == "float64" for c in tf.FEATURE_COLUMNS[:-1]))
        self.assertEqual(out["text_missing"].dtype, "int64")
        self.assertEqual(out["text_missing"].tolist(), [0, 0, 0, 1])
        self.assertTrue(out.loc[3, list(tf.FEATURE_COLUMNS[:-1])].isna().all())
        self.assertEqual(out.loc[1, "title_sinhala_share"], 8 / 12)

    def test_changing_another_videos_text_changes_no_feature(self):
        before = tf.text_features(text_rows())
        changed = text_rows()
        changed.at[1, "title"] = MIXED_EMOJI + "!!?"
        changed.at[1, "description"] = CHAPTERS * 3
        changed.at[1, "tags"] = ["p", "q", "r", "s"]
        after = tf.text_features(changed)
        pd.testing.assert_frame_equal(before.drop(index=1), after.drop(index=1))
        self.assertFalse(before.loc[1].equals(after.loc[1]))
        alone = tf.text_features(text_rows().iloc[[2]])
        pd.testing.assert_frame_equal(alone.reset_index(drop=True), before.iloc[[2]].reset_index(drop=True))

    def test_parquet_rows_with_list_tags_give_the_same_features(self):
        with tempfile.TemporaryDirectory() as tmp:
            table = pa.table({**{c: text_rows()[c] for c in ("video_id", "title", "description")},
                              "tags": pa.array(text_rows()["tags"].tolist(), type=pa.list_(pa.string()))})
            pq.write_table(table, Path(tmp) / "t.parquet")
            from_parquet = tf.text_features(pq.read_table(Path(tmp) / "t.parquet"))
        pd.testing.assert_frame_equal(from_parquet, tf.text_features(text_rows()))

    def test_duplicate_ids_are_refused(self):
        rows = pd.concat([text_rows(), text_rows().iloc[[0]]], ignore_index=True)
        with self.assertRaisesRegex(tf.TextError, "twice"):
            tf.text_features(rows)


class JoinTests(unittest.TestCase):
    def inputs(self):
        return pd.DataFrame({"video_id": [vid(2), vid(0), vid(3)], "duration_seconds": [30.0, 600.0, NaN],
                             "baseline_7": [1.5, 2.5, 3.5], "category_id_24": [1, 0, 0]})

    def test_run4_columns_are_identical_with_and_without_text(self):
        inputs, features = self.inputs(), tf.text_features(text_rows())
        joined = tf.join_text_features(inputs, features)
        self.assertEqual(list(joined.columns), [*inputs.columns, *tf.FEATURE_COLUMNS])
        pd.testing.assert_frame_equal(joined[list(inputs.columns)], inputs)
        self.assertEqual(joined["title_tamil_share"].tolist()[0], 1.0)  # vid(2) is the Tamil title
        self.assertEqual(joined["text_missing"].tolist(), [0, 0, 1])

    def test_an_input_video_without_a_text_row_is_refused(self):
        inputs = pd.concat([self.inputs(), pd.DataFrame({"video_id": [vid(9)]})], ignore_index=True)
        with self.assertRaisesRegex(tf.TextError, "no text row"):
            tf.join_text_features(inputs, tf.text_features(text_rows()))

    def test_inputs_that_already_hold_text_columns_are_refused(self):
        inputs = self.inputs().assign(tag_count=1)
        with self.assertRaisesRegex(tf.TextError, "already"):
            tf.join_text_features(inputs, tf.text_features(text_rows()))


def write_text(out_dir, source_dir, ids=None, *, holdout=False, missing=(), drop=()):
    """A text file written by text_backfill.write_output for the synthetic freeze or export in source_dir."""
    source = freeze.read_manifest(source_dir)
    ids = sorted(ids if ids is not None else pq.read_table(source_dir / freeze.PARQUET_NAME)
                 .column("video_id").unique().to_pylist())
    ids = [v for v in ids if v not in set(drop)]
    rows = {"video_id": ids, "title": [], "description": [], "tags": [], "fetched_at": []}
    for v in ids:
        gone = v in set(missing)
        rows["title"].append(None if gone else f"SYNTHETIC-TITLE-{v}")
        rows["description"].append(None if gone else f"SYNTHETIC-DESCRIPTION-{v}")
        rows["tags"].append(None if gone else ["SYNTHETIC-TAG"])
        rows["fetched_at"].append(datetime(2026, 12, 29, 5, 0, tzinfo=UTC))
    table = pa.table({name: pa.array(rows[name], type=tb.OUT_SCHEMA.field(name).type) for name in tb.OUT_SCHEMA.names},
                     schema=tb.OUT_SCHEMA)
    counts = {"requested": len(ids), "fetched": len(ids) - len(set(missing) & set(ids)),
              "missing": len(set(missing) & set(ids)), "empty_title": 0, "empty_description": 0, "no_tags": 0,
              "published_differs": 0}
    usage = tb.Usage()
    usage.requests = 3
    mode = tb.HOLDOUT if holdout else tb.DERANA
    out_dir.mkdir(parents=True, exist_ok=True)
    tb.write_output(table, counts, usage, source, out_dir / mode.out_name, out_dir / mode.manifest_name,
                    started=datetime(2026, 12, 29, 5, 0, tzinfo=UTC), finished=datetime(2026, 12, 29, 5, 1, tzinfo=UTC),
                    mode=mode)
    return out_dir / mode.out_name, out_dir / mode.manifest_name


class LoaderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.freeze_dir = write_freeze(self.tmp / freeze.FREEZE_NAME, 60)
        self.text_dir = self.tmp / "text_backfill"

    def rewrite_manifest(self, path, change):
        doc = json.loads(path.read_text(encoding="utf-8"))
        change(doc)
        path.write_text(json.dumps(doc), encoding="utf-8")

    def test_a_matching_file_loads(self):
        write_text(self.text_dir, self.freeze_dir, missing={vid(4)})
        table, manifest, source = tf.load_derana_text(self.text_dir, self.freeze_dir)
        self.assertEqual(table.num_rows, 60)
        self.assertEqual(source["freeze_id"], "freeze_2026-12-13")
        self.assertEqual((manifest["counts"]["fetched"], manifest["counts"]["missing"]), (59, 1))
        self.assertEqual(tf.text_features(table)["text_missing"].sum(), 1)

    def test_hash_and_count_mismatches_are_refused(self):
        cases = {
            "parquet hash": lambda d: d["files"].update(parquet_sha256="0" * 64),
            "content hash": lambda d: d.update(content_sha256="0" * 64),
            "parquet name": lambda d: d["files"].update(parquet="other.parquet"),
            "counts": lambda d: d["counts"].update(missing=5),
            "source freeze": lambda d: d["source"].update(freeze_id="practice"),
            "source content": lambda d: d["source"].update(content_sha256="0" * 64),
            "organizations": lambda d: d["source"].update(organizations=["capital_maharaja"]),
        }
        for name, change in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                parquet, manifest = write_text(Path(tmp), self.freeze_dir)
                self.rewrite_manifest(manifest, change)
                with self.assertRaises(tf.TextError) as caught:
                    tf.load_derana_text(Path(tmp), self.freeze_dir)
                self.assertNotIn("SYNTHETIC", str(caught.exception))

    def test_a_changed_parquet_is_refused(self):
        parquet, _ = write_text(self.text_dir, self.freeze_dir)
        pq.write_table(pq.read_table(parquet).slice(0, 59), parquet)
        with self.assertRaisesRegex(tf.TextError, "file hash"):
            tf.load_derana_text(self.text_dir, self.freeze_dir)

    def test_video_ids_must_equal_the_freeze_exactly(self):
        write_text(self.text_dir, self.freeze_dir, drop={vid(7)})  # 59 of the freeze's 60 videos
        with self.assertRaisesRegex(tf.TextError, "video ids"):
            tf.load_derana_text(self.text_dir, self.freeze_dir)
        with tempfile.TemporaryDirectory() as tmp:
            write_text(Path(tmp), self.freeze_dir, ids=[vid(n) for n in range(1, 61)])  # one id swapped
            with self.assertRaisesRegex(tf.TextError, "video ids"):
                tf.load_derana_text(Path(tmp), self.freeze_dir)

    def test_the_freeze_itself_is_verified(self):
        write_text(self.text_dir, self.freeze_dir)
        (self.freeze_dir / freeze.PARQUET_NAME).write_bytes(b"not the freeze")
        with self.assertRaises((tf.TextError, freeze.FreezeError)):
            tf.load_derana_text(self.text_dir, self.freeze_dir)

    def test_the_derana_loader_never_opens_the_holdout_file(self):
        holdout_dir = write_holdout(self.tmp / "evaluation_2026-12-13", 30)
        write_text(self.text_dir, holdout_dir, holdout=True)
        with self.assertRaisesRegex(tf.TextError, "missing"):  # only the holdout file exists
            tf.load_derana_text(self.text_dir, self.freeze_dir)
        write_text(self.text_dir, self.freeze_dir)
        opened = []
        real = tf.verify_text
        with patch.object(tf, "verify_text", side_effect=lambda p, m: opened.append((p.name, m.name)) or real(p, m)):
            tf.load_derana_text(self.text_dir, self.freeze_dir)
        self.assertEqual(opened, [(tb.OUT_NAME, tb.MANIFEST_NAME)])

    def test_a_derana_named_file_from_the_holdout_is_refused(self):
        holdout_dir = write_holdout(self.tmp / "evaluation_2026-12-13", 30)
        source = freeze.read_manifest(holdout_dir)
        with patch.object(tb, "DERANA", tb.HOLDOUT._replace(out_name=tb.OUT_NAME, manifest_name=tb.MANIFEST_NAME)):
            write_text(self.text_dir, holdout_dir, holdout=False)
        self.assertEqual(json.loads((self.text_dir / tb.MANIFEST_NAME).read_text())["source"]["freeze_id"],
                         source["freeze_id"])
        with self.assertRaises(tf.TextError):
            tf.load_derana_text(self.text_dir, self.freeze_dir)

    def test_the_holdout_loader_checks_the_export(self):
        holdout_dir = write_holdout(self.tmp / "evaluation_2026-12-13", 30)
        write_text(self.text_dir, holdout_dir, holdout=True)
        table, manifest, source = tf.load_holdout_text(self.text_dir, holdout_dir)
        self.assertEqual((table.num_rows, source["freeze_id"]), (30, "evaluation_2026-12-13"))
        with self.assertRaises(tf.TextError):
            tf.load_holdout_text(self.text_dir, self.freeze_dir)  # the training freeze is not the export

    def test_defaults_are_the_real_paths(self):
        self.assertEqual(tf.TEXT_DIR, ROOT / "research/component_1/results/text_backfill")
        self.assertEqual(tf.load_derana_text.__defaults__, (tf.TEXT_DIR, freeze.RESULTS / "freeze_2026-12-13"))


class CheckCommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.freeze_dir = write_freeze(self.tmp / freeze.FREEZE_NAME, 60)
        self.text_dir = self.tmp / "text_backfill"

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tf.main(list(argv), text_dir=self.text_dir, freeze_dir=self.freeze_dir,
                           holdout_dir=self.tmp / "absent")
        return code, out.getvalue(), err.getvalue()

    def test_check_prints_counts_and_hashes_only(self):
        _, manifest_path = write_text(self.text_dir, self.freeze_dir, missing={vid(1), vid(2)})
        with patch.object(tf, "text_features", side_effect=AssertionError("no feature is computed")):
            code, out, err = self.run_main("--check")
        self.assertEqual(code, 0, err)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertIn(f"parquet sha256 {manifest['files']['parquet_sha256']}: matches the manifest", out)
        self.assertIn("video ids equal the freeze_2026-12-13 video ids exactly (60)", out)
        self.assertIn("returned by the API 58, not returned 2", out)
        self.assertIn("check OK: no feature computed, no text printed", out)
        self.assertNotIn("SYNTHETIC", out + err)

    def test_a_refused_check_exits_2_without_text(self):
        write_text(self.text_dir, self.freeze_dir)
        self.rewrite = json.loads((self.text_dir / tb.MANIFEST_NAME).read_text(encoding="utf-8"))
        self.rewrite["content_sha256"] = "0" * 64
        (self.text_dir / tb.MANIFEST_NAME).write_text(json.dumps(self.rewrite), encoding="utf-8")
        code, out, err = self.run_main("--check")
        self.assertEqual(code, 2)
        self.assertIn("text check refused: Parquet content does not match the manifest", err)
        self.assertNotIn("SYNTHETIC", out + err)

    def test_check_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            tf.main([])


if __name__ == "__main__":
    unittest.main()
