import tempfile
import unittest
from pathlib import Path

import pandas as pd

from research.component_2.feasibility_experiment.annotation_schema import (
    REVIEW_ANNOTATION_FIELDS, validate_annotation_frame,
)
from research.component_2.feasibility_experiment.experiment_4d_language_domain import (
    blank_review, script_group, select_news, run,
)
from research.component_2.feasibility_experiment.experiment_4c_local_intents import text_key


def fixture():
    return pd.DataFrame([
        dict(comment_id=f'c{i}-{j}', video_id=f'v{i}', channel_name='News',
             comment_text=f'Please upload another video number {i} item {j}',
             video_title='News context', video_description='Original context',
             primary_signal='SPAM_OR_IRRELEVANT', predicted_intent='ORDINARY_REACTION')
        for i in range(12) for j in range(3)
    ])


class LanguageDomainTests(unittest.TestCase):
    def test_script_detection_is_not_language_identification(self):
        self.assertEqual(script_group('meka gena video ekak danna'), 'latin')
        self.assertEqual(script_group('please upload another video'), 'latin')
        self.assertEqual(script_group('මේ ගැන video එකක්'), 'mixed')
        self.assertEqual(script_group('සිංහල'), 'sinhala')

    def test_selection_is_reproducible_even_after_input_order_changes(self):
        a, _ = select_news(fixture(), set(), set(), set(), 3, 2)
        b, _ = select_news(fixture().sample(frac=1, random_state=4), set(), set(), set(), 3, 2)
        self.assertEqual(a.comment_id.tolist(), b.comment_id.tolist())

    def test_video_and_comment_boundaries_are_enforced(self):
        frame = fixture()
        a, audit = select_news(frame, {'v0'}, {'c1-0'}, {text_key(frame.iloc[6].comment_text)}, 3, 2)
        self.assertNotIn('v0', set(a.video_id))
        self.assertNotIn('c1-0', set(a.comment_id))
        self.assertNotIn(text_key(frame.iloc[6].comment_text), set(a.text_key))
        self.assertEqual(audit['blocked_video'], 3)
        self.assertEqual(a.comment_id.nunique(), 5)
        self.assertEqual(a.video_id.nunique(), 5)

    def test_random_probability_matches_two_stage_design(self):
        a, _ = select_news(fixture(), set(), set(), set(), 3, 2)
        arm = a[a.selection_arm.eq('random_video_then_comment')]
        self.assertEqual(len(arm), 3)
        for row in arm.itertuples():
            self.assertAlmostEqual(row.inclusion_probability, 3 / 12 / 3)
        self.assertTrue(a.loc[a.selection_arm.eq('rule_enriched'), 'inclusion_probability'].eq('').all())

    def test_duplicate_source_ids_fail_before_selection(self):
        frame = fixture()
        frame.loc[1, 'comment_id'] = frame.loc[0, 'comment_id']
        with self.assertRaises(ValueError):
            select_news(frame, set(), set(), set(), 3, 2)

    def test_insufficient_candidate_videos_fail_without_biased_fallback(self):
        frame = fixture()
        frame['comment_text'] = '🙂'
        with self.assertRaisesRegex(ValueError, 'candidates'):
            select_news(frame, set(), set(), set(), 3, 2)

    def test_template_never_leaks_labels_predictions_or_sampling_flags(self):
        frame, _ = select_news(fixture(), set(), set(), set(), 3, 2)
        out = blank_review(frame, 'TEST')
        self.assertTrue(out[REVIEW_ANNOTATION_FIELDS].eq('').all().all())
        for column in ('primary_signal', 'predicted_intent', 'selection_arm', 'rule_evidence', 'inclusion_probability'):
            self.assertNotIn(column, out)
        self.assertTrue(out.filter(regex='_(language|script|context_needed|context_sufficient|language_notes)$').eq('').all().all())

    def test_raw_unicode_and_context_preserved_exactly(self):
        frame = fixture().iloc[:1].copy()
        original = 'මේ ගැන  thawath video එකක් e\u0301 🙂\nplease'
        frame['comment_text'] = original
        frame['parent_comment_text'] = 'සිංහල parent'
        out = blank_review(frame, 'TEST')
        self.assertEqual(out.raw_comment_text.iloc[0], original)
        self.assertEqual(out.parent_comment_text.iloc[0], 'සිංහල parent')
        self.assertNotEqual(out.normalized_text.iloc[0], original)
        validate_annotation_frame(out)

    def test_missing_parent_not_fabricated(self):
        frame = fixture().iloc[:1].copy()
        frame['is_reply'] = True
        frame['parent_context_status'] = 'MISSING'
        out = blank_review(frame, 'TEST')
        self.assertEqual(out.parent_comment_text.iloc[0], '')
        self.assertEqual(out.parent_context_status.iloc[0], 'MISSING')

    def test_selection_does_not_modify_input(self):
        frame = fixture()
        before = frame.copy(deep=True)
        select_news(frame, set(), set(), set(), 3, 2)
        pd.testing.assert_frame_equal(frame, before)

    def test_existing_output_refused_before_accessing_any_data(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, 'overwrite'):
                run(Path('/nonexistent'), Path('/nonexistent'), Path(folder))

    def test_output_outside_ignored_directory_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, 'ignored'):
                run(Path(folder) / 'package', Path(folder), Path(folder) / 'outside')


if __name__ == '__main__':
    unittest.main()
