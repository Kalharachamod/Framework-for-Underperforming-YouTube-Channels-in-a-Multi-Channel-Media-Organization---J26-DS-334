import unittest
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from research.component_2.feasibility_experiment.compare_experiment_4b_development import detect_names,target_metrics,compare
from research.component_2.feasibility_experiment.evaluate_experiment_4b import digest


class NameComparisonTests(unittest.TestCase):
    def test_latin_word_boundary_and_case(self):
        self.assertEqual([r['target'] for r in detect_names('GO JANANI! Not jananita.',{'Janani':['janani']})],['Janani'])
        self.assertEqual(detect_names('jananita',{'Janani':['janani']}),[])

    def test_sinhala_suffix_matching(self):
        names={'Janani':['\u0da2\u0db1\u0db1\u0dd2']}
        self.assertEqual(detect_names('\u0da2\u0db1\u0db1\u0dd2\u0da7',names)[0]['target'],'Janani')

    def test_first_mention_order_duplicate_aliases_and_cap(self):
        names={x:[x,x.lower()] for x in ['Janani','Nipuni','Brian','Dasith']}
        self.assertEqual([r['target'] for r in detect_names('Brian, Janani, Brian, Dasith, Nipuni',names)],['Brian','Janani','Dasith'])

    def test_same_scope_excludes_generic_targets(self):
        gold=[{'review_id':'x','targets':[{'target':'Janani'},{'target':'JUDGES'}]}]
        pred=[{'review_id':'x','targets':[{'target':'Janani'}]}]
        m=target_metrics(gold,pred,{'Janani'})
        self.assertEqual(m['f1'],1)
        self.assertEqual(m['fn'],0)

    def test_missing_and_extra_targets_count(self):
        gold=[{'review_id':'x','targets':[{'target':'Janani'}]}]
        pred=[{'review_id':'x','targets':[{'target':'Brian'}]}]
        m=target_metrics(gold,pred,{'Janani','Brian'})
        self.assertEqual((m['tp'],m['fp'],m['fn']),(0,1,1))
        self.assertEqual(m['f1'],0)

    def test_no_targets_produces_undefined_ratio(self):
        x=[{'review_id':'x','targets':[]}]
        self.assertIsNone(target_metrics(x,x,{'Janani'})['f1'])

    def test_missing_or_duplicate_ids_fail(self):
        x=[{'review_id':'x','targets':[]}]
        for pred in ([],x+x,[{'review_id':'y','targets':[]}]):
            with self.assertRaises(ValueError):target_metrics(x,pred,{'Janani'})

    def test_partial_batch_is_compared_only_against_matching_twenty_comments(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);freeze=root/'freeze';run=root/'run';freeze.mkdir();run.mkdir()
            inputs=[{'review_id':f'PD-{i:02d}','comment':'Janani','parent_comment':'','video_title':'synthetic'} for i in range(1,41)]
            gold=[{'review_id':r['review_id'],'intent':'ORDINARY_REACTION','targets':[{'target':'Janani','stance':'SUPPORT'}]} for r in inputs]
            for name,value in [('development_inputs_40.json',inputs),('development_gold_40.json',gold)]:
                (freeze/name).write_text(json.dumps(value))
            manifest={'frozen_file_sha256':{name:digest(freeze/name) for name in ('development_inputs_40.json','development_gold_40.json')}}
            (freeze/'freeze_manifest.json').write_text(json.dumps(manifest))
            plan={'status':'FAILED','sources':{},'freeze_manifest_sha256':digest(freeze/'freeze_manifest.json'),
                  'prompt_sha256':'synthetic','safe_http_code':504,'safe_error_type':'ServerError','requests_attempted':2}
            (run/'run_manifest.json').write_text(json.dumps(plan))
            predictions=[{**r,'targets':[]} for r in gold[:20]]
            (run/'batch_1_response.json').write_text(json.dumps({'text':json.dumps(predictions)}))
            with patch('research.component_2.feasibility_experiment.compare_experiment_4b_development.roster',return_value=({'Janani':['Janani']},0)):
                result=compare(freeze,root,run,root/'comparison')
            self.assertEqual(result['status'],'PARTIAL_COMPARISON_GEMINI_FAILED')
            self.assertEqual(result['partial_comparison']['n'],20)
            self.assertEqual(result['partial_comparison']['gemini_main_targets']['fn'],20)
            self.assertEqual(result['name_matching']['n'],40)
            self.assertEqual(result['partial_comparison']['name_matching']['tp'],20)
