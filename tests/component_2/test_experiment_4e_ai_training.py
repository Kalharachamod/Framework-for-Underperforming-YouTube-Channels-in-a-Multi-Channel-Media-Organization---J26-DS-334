import tempfile
import unittest
from pathlib import Path

import pandas as pd

from research.component_2.feasibility_experiment.experiment_4e_ai_training import (
    LABELS, rank, require_fresh_output, sample_arm, sample_domain,
)
from research.component_2.feasibility_experiment.experiment_4c_local_intents import text_key


def fixture():
    rows = [dict(comment_id=f'c{i}', video_id=f'v{i//4}',
                 comment_text=f'Please upload episode number {i}' if i < 8 else f'good wishes {i}')
            for i in range(40)]
    frame = pd.DataFrame(rows)
    frame['text_key'] = frame.comment_text.map(text_key)
    return frame


class AITrainingTests(unittest.TestCase):
    def test_eight_intent_taxonomy_is_not_redefined(self):
        self.assertEqual(len(LABELS), 8)
        self.assertIn('TOPICAL_INTEREST_OR_DISCUSSION', LABELS)
        self.assertIn('UNCLEAR', LABELS)

    def test_sampling_deterministic_and_input_order_independent(self):
        f = fixture()
        a = sample_arm(f, 12, 'test')
        b = sample_arm(f.sample(frac=1, random_state=7), 12, 'test')
        self.assertEqual(a.comment_id.tolist(), b.comment_id.tolist())

    def test_excluded_ids_and_normalized_duplicate_text_never_selected(self):
        f = fixture()
        f.loc[1, 'text_key'] = f.loc[0, 'text_key']
        out = sample_arm(f, 10, 'test', excluded_ids={'c2'}, excluded_texts={f.text_key.iloc[3]})
        self.assertNotIn('c2', set(out.comment_id))
        self.assertNotIn(f.text_key.iloc[3], set(out.text_key))
        self.assertEqual(out.text_key.nunique(), len(out))

    def test_video_cap_enforced(self):
        out = sample_arm(fixture(), 10, 'test', max_video=1)
        self.assertEqual(out.video_id.nunique(), len(out))

    def test_insufficient_sample_fails_without_reusing_rows(self):
        with self.assertRaises(ValueError):
            sample_arm(fixture(), 11, 'test', max_video=1)

    def test_candidate_shortage_has_explicit_random_provenance(self):
        f = fixture()
        f['comment_text'] = ['ordinary reaction ' + str(i) for i in range(len(f))]
        out = sample_domain(f, 10, 'shortage')
        self.assertEqual(len(out), 10)
        self.assertEqual(out.comment_id.nunique(), 10)
        self.assertEqual(out.selection_arm.value_counts().to_dict(), {
            'random_rank_with_video_cap_and_text_deduplication': 5,
            'random_fill_due_to_insufficient_rule_candidates': 5,
        })

    def test_zero_sample_is_empty_and_negative_rejected(self):
        self.assertTrue(sample_arm(fixture(), 0, 'empty').empty)
        with self.assertRaises(ValueError):
            sample_arm(fixture(), -1, 'negative')

    def test_existing_outputs_cannot_overwrite_ai_or_human_annotations(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, 'overwrite'):
                require_fresh_output(Path(folder), Path(folder))

    def test_private_outputs_must_stay_below_ignored_outputs(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, 'ignored'):
                require_fresh_output(Path(folder) / 'private', Path(folder) / 'package')

    def test_sampling_does_not_modify_original_text_or_rows(self):
        f = fixture()
        original = f.copy(deep=True)
        sample_domain(f, 10, 'preserve')
        pd.testing.assert_frame_equal(f, original)

    def test_namespace_changes_order_without_changing_source_ids(self):
        f = fixture()
        self.assertNotEqual(rank('c1', 'a'), rank('c1', 'b'))
        self.assertTrue(set(sample_arm(f, 10, 'a').comment_id) <= set(f.comment_id))


if __name__ == '__main__':
    unittest.main()
