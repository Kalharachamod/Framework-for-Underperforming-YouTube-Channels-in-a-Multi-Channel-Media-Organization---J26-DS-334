import unittest
import pandas as pd
from research.component_2.feasibility_experiment.experiment_4f_reviewed_comparison import apply_adjudications, assert_disjoint, OVERRIDES

class ReviewedComparisonTests(unittest.TestCase):
    def fixture(self):
        return pd.DataFrame([dict(review_id=rid,annotator_1_primary_signal='CONTENT_QUALITY_FEEDBACK',annotator_1_actionable_content_demand='NO',raw_comment_text='සිංහල Singlish ❤️') for rid in list(OVERRIDES)+['AIQC-055']])

    def test_original_annotations_and_unicode_preserved(self):
        f=self.fixture();before=f.copy(deep=True);out=apply_adjudications(f)
        pd.testing.assert_frame_equal(f,before)
        pd.testing.assert_frame_equal(out[f.columns],before)

    def test_ai_decisions_not_misrepresented_as_human_gold(self):
        out=apply_adjudications(self.fixture()).set_index('review_id')
        self.assertIn('NOT_INDEPENDENT_HUMAN_GOLD',out.loc['AIQC-060','effective_label_provenance'])
        self.assertEqual(out.loc['AIQC-029','effective_intent'],'ORDINARY_REACTION')
        self.assertEqual(out.loc['AIQC-055','effective_intent'],'CONTENT_QUALITY_FEEDBACK')

    def test_missing_or_duplicate_ids_fail(self):
        f=self.fixture()
        with self.assertRaises(ValueError):apply_adjudications(f.iloc[1:])
        with self.assertRaises(ValueError):apply_adjudications(pd.concat([f,f.iloc[:1]]))

    def test_each_leakage_boundary_rejected(self):
        a=pd.DataFrame([dict(comment_id='a',video_id='v1',text_key='t1')])
        for col in a.columns:
            b=pd.DataFrame([dict(comment_id='b',video_id='v2',text_key='t2')]);b[col]=a[col]
            with self.subTest(col=col),self.assertRaises(ValueError):assert_disjoint(a,b)

    def test_disjoint_frames_accepted(self):
        a=pd.DataFrame([dict(comment_id='a',video_id='v1',text_key='t1')]);b=pd.DataFrame([dict(comment_id='b',video_id='v2',text_key='t2')])
        assert_disjoint(a,b)

if __name__=='__main__':unittest.main()
