import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from research.component_2.feasibility_experiment.experiment_4c_local_intents import (
    LABELS,bootstrap_intervals,components,filter_training,majority_label,make_tfidf,metrics,text_key,
)


class LocalIntentTests(unittest.TestCase):
    def test_filter_reserves_news_excludes_videos_and_cross_partition_text(self):
        frame=pd.DataFrame([
            {'review_id':'a','channel_name':'Ada Derana','video_id':'news','comment_text':'news'},
            {'review_id':'b','channel_name':'Dream Star','video_id':'blocked','comment_text':'other'},
            {'review_id':'c','channel_name':'Dream Star','video_id':'c','comment_text':' Duplicate   Text '},
            {'review_id':'d','channel_name':'Dream Star','video_id':'d','comment_text':'eligible'},
        ])
        clean,audit=filter_training(frame,{'blocked'},{text_key('duplicate text')})
        self.assertEqual(clean.review_id.tolist(),['d'])
        self.assertEqual(audit['news_and_sports_reserved'],1)
        self.assertEqual(audit['evaluation_or_prompt_video_rows_excluded'],1)
        self.assertEqual(audit['cross_partition_exact_normalized_text_excluded'],1)
        self.assertEqual(len(frame),4)

    def test_normalized_duplicate_hash_preserves_unicode_canonical_equivalence(self):
        self.assertEqual(text_key(' Caf\u00e9  '),text_key('cafe\u0301'))
        self.assertNotEqual(text_key('\u0dc3\u0dd2\u0d82\u0dc4\u0dbd'),text_key('Sinhala'))

    def test_duplicate_text_connects_videos_transitively_for_cv(self):
        frame=pd.DataFrame({'video_id':['v1','v2','v2','v3','v4'],
            'text_key':['same','same','link','link','unique']})
        groups=components(frame)
        self.assertEqual(len(set(groups[:4])),1)
        self.assertNotEqual(groups[0],groups[4])

    def test_same_video_never_split_by_duplicate_grouping(self):
        f=pd.DataFrame({'video_id':['v1','v1','v2'],'text_key':['x','y','z']})
        g=components(f)
        self.assertEqual(g[0],g[1]);self.assertNotEqual(g[1],g[2])

    def test_tfidf_vocabulary_is_fitted_on_training_only(self):
        model=make_tfidf(1.0)
        model.fit(['training singing voice','training channel update','great performance here','update episode now'],
            ['ORDINARY_REACTION','INFORMATION_NEED','ORDINARY_REACTION','INFORMATION_NEED'])
        before=dict(model.named_steps['features'].transformer_list)['word'].vocabulary_.copy()
        model.predict(['evaluationonlytoken not seen'])
        after=dict(model.named_steps['features'].transformer_list)['word'].vocabulary_
        self.assertEqual(before,after)
        self.assertNotIn('evaluationonlytoken',after)

    def test_majority_uses_training_labels_with_deterministic_tie(self):
        self.assertEqual(majority_label(['ORDINARY_REACTION','ORDINARY_REACTION','INFORMATION_NEED']),'ORDINARY_REACTION')
        self.assertEqual(majority_label(['ORDINARY_REACTION','INFORMATION_NEED']),'INFORMATION_NEED')

    def test_fixed_macro_f1_and_supported_macro_f1_are_distinct(self):
        result=metrics(np.array(['ORDINARY_REACTION']*3),np.array(['ORDINARY_REACTION']*3))
        self.assertEqual(result['accuracy'],1)
        self.assertEqual(result['macro_f1_fixed_eight'],1/8)
        self.assertEqual(result['macro_f1_gold_supported'],1)
        self.assertEqual(result['per_class']['SPAM_OR_IRRELEVANT']['support'],0)
        self.assertIsNone(result['per_class']['SPAM_OR_IRRELEVANT']['recall'])

    def test_confusion_orientation_and_rare_class_support(self):
        result=metrics(np.array(['INFORMATION_NEED']),np.array(['ORDINARY_REACTION']))
        a,b=LABELS.index('INFORMATION_NEED'),LABELS.index('ORDINARY_REACTION')
        self.assertEqual(result['confusion_matrix_gold_rows'][a][b],1)
        self.assertEqual(result['per_class']['INFORMATION_NEED']['f1'],0)

    def test_video_bootstrap_is_paired_and_reproducible(self):
        frame=pd.DataFrame({'video_id':['v1','v1','v2','v3'],
            'primary_signal':['ORDINARY_REACTION','ORDINARY_REACTION','INFORMATION_NEED','INFORMATION_NEED']})
        truth=frame.primary_signal.to_numpy()
        preds={'majority':np.repeat('ORDINARY_REACTION',4),'local':truth.copy()}
        a=bootstrap_intervals(frame,preds,n=25,seed=12)
        b=bootstrap_intervals(frame,preds,n=25,seed=12)
        self.assertEqual(a,b)
        self.assertEqual(a['resampling_unit'],'video')
        self.assertGreaterEqual(a['paired_macro_f1_difference_vs_majority_95']['local'][0],0)


if __name__=='__main__':unittest.main()
