from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from research.component_2.feasibility_experiment.evaluate_experiment_4b import (
    classification, score, score_file, validate_records, label_records,
)


def record(rid='x', intent='ORDINARY_REACTION', pairs=()):
    return {'review_id':rid,'intent':intent,'targets':[{'target':t,'stance':s} for t,s in pairs]}


class EvaluationTests(unittest.TestCase):
    def test_development_action_issue_is_preserved_but_final_labels_are_strict(self):
        row={'review_id':'PD-13','intent':'ORDINARY_REACTION','requested_action':'synthetic review note'}
        with self.assertRaises(ValueError):label_records([row])
        self.assertEqual(label_records([row],strict_actions=False)[0]['requested_action'],row['requested_action'])

    def test_duplicate_generic_people_are_not_overwritten(self):
        gold=[record(pairs=[('OTHER_CONTESTANT','SUPPORT'),('OTHER_CONTESTANT','SUPPORT')])]
        pred=[record(pairs=[('OTHER_CONTESTANT','SUPPORT')])]
        result=score(gold,pred)
        self.assertEqual(result['target_category_multiset']['tp'],1)
        self.assertEqual(result['target_category_multiset']['fn'],1)
        self.assertAlmostEqual(result['target_category_multiset']['recall'],.5)

    def test_stance_conflict_is_counted(self):
        g=[record(pairs=[('Janani','SUPPORT')])]
        p=[record(pairs=[('Janani','CRITICISE')])]
        s=score(g,p)
        self.assertEqual(s['target_category_multiset']['f1'],1)
        self.assertEqual(s['joint_category_stance_multiset']['f1'],0)
        self.assertEqual(s['stance_on_shared_categories']['accuracy'],0)

    def test_repeated_categories_have_order_independent_pair_score(self):
        g=[record(pairs=[('OTHER_CONTESTANT','SUPPORT'),('OTHER_CONTESTANT','NEUTRAL')])]
        p=[record(pairs=[('OTHER_CONTESTANT','NEUTRAL'),('OTHER_CONTESTANT','SUPPORT')])]
        self.assertEqual(score(g,p)['joint_category_stance_multiset']['f1'],1)

    def test_missing_and_extra_prediction_ids_fail(self):
        for preds in ([],[record('other')],[record(),record('extra')]):
            with self.assertRaises(ValueError):score([record()],preds)

    def test_duplicate_prediction_ids_fail(self):
        with self.assertRaises(ValueError):score([record()],[record(),record()])

    def test_invalid_taxonomy_fails(self):
        for value in [record(intent='POSITIVE'),record(pairs=[('Invented','SUPPORT')]),record(pairs=[('Janani','LOVE')])]:
            with self.assertRaises(ValueError):validate_records([value])

    def test_three_target_limit_and_named_duplicates_fail(self):
        for pairs in [[('Janani','SUPPORT')]*2,[('OTHER_CONTESTANT','NEUTRAL')]*4]:
            with self.assertRaises(ValueError):validate_records([record(pairs=pairs)])

    def test_undefined_metrics_are_null(self):
        s=score([record()],[record()])
        self.assertIsNone(s['target_category_multiset']['precision'])
        self.assertIsNone(s['stance_on_shared_categories']['accuracy'])
        self.assertIsNone(s['intent']['kappa'])

    def test_fixed_and_observed_macro_f1_are_explicit(self):
        s=score([record()],[record()])['intent']
        self.assertEqual(s['macro_f1_observed_labels'],1)
        self.assertEqual(s['macro_f1_fixed_labels'],1/8)

    def test_confusion_matrix_direction(self):
        s=classification(['SUPPORT'],['CRITICISE'],['SUPPORT','CRITICISE'])
        self.assertEqual(s['confusion_matrix_gold_rows'],[[0,1],[0,0]])

    def test_saved_predictions_and_multilingual_notes(self):
        from research.component_2.feasibility_experiment.evaluate_experiment_4b import digest
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            gold=[{**record(),'notes':'Sinhala Unicode: \u0dc3\u0dd2\u0d82\u0dc4\u0dbd'}]
            (p/'development_gold_40.json').write_text(json.dumps(gold,ensure_ascii=False),encoding='utf-8')
            (p/'freeze_manifest.json').write_text(json.dumps({'frozen_file_sha256':{'development_gold_40.json':digest(p/'development_gold_40.json')}}))
            (p/'pred.json').write_text(json.dumps([record()]))
            result=score_file(p,p/'pred.json','development',p/'score.json')
            self.assertEqual(result['intent']['accuracy'],1)
            self.assertEqual(result['per_comment_audit'][0]['gold']['notes'],gold[0]['notes'])
            with self.assertRaises(ValueError):score_file(p,p/'pred.json','development',p/'score.json')

    def test_frozen_artifact_tampering_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'development_gold_40.json').write_text('[]')
            (p/'freeze_manifest.json').write_text(json.dumps({'frozen_file_sha256':{'development_gold_40.json':'wrong'}}))
            with self.assertRaises(ValueError):score_file(p,p/'absent.json','development',p/'score.json')

    def test_group_scores_and_video_bootstrap_are_reproducible(self):
        from research.component_2.feasibility_experiment.evaluate_experiment_4b import digest
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            gold=[record('one',pairs=[('Janani','SUPPORT')]),record('two',intent='INFORMATION_NEED')]
            meta=[{'review_id':'one','video_id':'v1','stratum':'random','script':'latin'},
                  {'review_id':'two','video_id':'v2','stratum':'contestant_mention','script':'mixed'}]
            (p/'gold_200.json').write_text(json.dumps(gold))
            (p/'evaluation_metadata.json').write_text(json.dumps(meta))
            (p/'freeze_manifest.json').write_text(json.dumps({'frozen_file_sha256':{n:digest(p/n) for n in ['gold_200.json','evaluation_metadata.json']}}))
            (p/'pred.json').write_text(json.dumps([record('one'),record('two',intent='INFORMATION_NEED')]))
            a=score_file(p,p/'pred.json','evaluation',p/'a.json',bootstrap=20)
            b=score_file(p,p/'pred.json','evaluation',p/'b.json',bootstrap=20)
            self.assertEqual(a['video_bootstrap'],b['video_bootstrap'])
            self.assertEqual(set(a['by_group']['script']),{'latin','mixed'})
            self.assertEqual(a['target_category_multiset']['fn'],1)


if __name__=='__main__':unittest.main()
