import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from research.component_2.feasibility_experiment.run_experiment_4b_development import (
    build_prompt, run, schema, validate_predictions,
)
from research.component_2.feasibility_experiment.evaluate_experiment_4b import digest

MOD='research.component_2.feasibility_experiment.run_experiment_4b_development'


class DevelopmentRunTests(unittest.TestCase):
    def test_generic_targets_preserve_two_people(self):
        pred={'review_id':'PD-01','intent':'ORDINARY_REACTION','reason':'synthetic evidence','requested_action':None,
              'targets':[{'target':'OTHER_CONTESTANT','stance':'SUPPORT','entity_name':'person A'},
                         {'target':'OTHER_CONTESTANT','stance':'SUPPORT','entity_name':'person B'}]}
        validate_predictions([pred],['PD-01'])
        self.assertEqual(len(pred['targets']),2)

    def test_invalid_action_reason_and_duplicate_ids_rejected(self):
        base={'review_id':'PD-01','intent':'ORDINARY_REACTION','reason':'synthetic','requested_action':None,'targets':[]}
        for preds in [[{**base,'requested_action':'invented action'}],[{**base,'intent':'EXPLICIT_CONTENT_REQUEST'}],
                      [{**base,'reason':''}],[base,base]]:
            with self.assertRaises(ValueError):validate_predictions(preds,['PD-01'])

    def test_prompt_contract_preserves_generic_entries(self):
        text=build_prompt({'Janani':['Janani']},'synthetic guide')
        self.assertIn('separate target entries',text)
        self.assertEqual(schema()['items']['properties']['targets']['maxItems'],3)

    def test_completed_run_cannot_be_replayed(self):
        with tempfile.TemporaryDirectory() as d,patch('google.genai.Client') as client:
            p=Path(d);(p/'run_manifest.json').write_text(json.dumps({'status':'COMPLETE'}))
            with self.assertRaises(ValueError):run(p,p)
            client.assert_not_called()

    def mock_run(self,fail=False):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);freeze=p/'freeze';freeze.mkdir();out=p/'run';out.mkdir()
            (freeze/'freeze_manifest.json').write_text('{}')
            inputs=[{'review_id':f'PD-{i:02d}','comment':'synthetic Sinhala \u0dc3\u0dd2\u0d82\u0dc4\u0dbd','parent_comment':'','video_title':'synthetic title'} for i in range(1,41)]
            (out/'inputs_40.json').write_text(json.dumps(inputs))
            (out/'prompt.txt').write_text('synthetic guide')
            (out/'response_schema.json').write_text(json.dumps(schema()))
            plan={'status':'PREPARED','model':'synthetic-model','freeze_manifest_sha256':digest(freeze/'freeze_manifest.json'),
                  'prompt_sha256':digest(out/'prompt.txt'),'inputs_sha256':digest(out/'inputs_40.json'),'schema_sha256':digest(out/'response_schema.json')}
            (out/'run_manifest.json').write_text(json.dumps(plan))
            client=Mock();context=Mock();context.__enter__=Mock(return_value=client);context.__exit__=Mock(return_value=False)
            def response(**kw):
                if fail:raise RuntimeError('sensitive exception text must never appear in diagnostics')
                data=json.loads(kw['contents'])
                self.assertTrue(all(set(r)=={'review_id','comment','parent_comment','video_title'} for r in data))
                rr=Mock();rr.text=json.dumps([{'review_id':r['review_id'],'intent':'ORDINARY_REACTION','targets':[],
                    'requested_action':None,'reason':'synthetic evidence'} for r in data])
                rr.model_version='synthetic';rr.usage_metadata=None;rr.candidates=[]
                return rr
            client.models.generate_content.side_effect=response
            metric={'n':40,'intent':{'accuracy':1,'macro_f1_observed_labels':1},'target_category_multiset':{'f1':None}}
            log=io.StringIO()
            with patch('google.genai.Client',return_value=context),patch.dict('os.environ',{'GEMINI_API_KEY':'synthetic-test-key'}),patch(MOD+'.score_file',return_value=metric),contextlib.redirect_stdout(log):
                if fail:
                    with self.assertRaises(SystemExit):run(freeze,out)
                else:run(freeze,out)
            result=json.loads((out/'run_manifest.json').read_text())
            self.assertNotIn('sensitive exception text',log.getvalue())
            self.assertNotIn('synthetic-test-key',log.getvalue())
            self.assertEqual(client.models.generate_content.call_count,1 if fail else 2)
            self.assertEqual(result['status'],'FAILED' if fail else 'COMPLETE')
            if not fail:self.assertEqual(len(json.loads((out/'predictions_40.json').read_text())),40)

    def test_two_batches_exclude_human_label_fields(self):self.mock_run()

    def test_failure_stops_without_retry_or_secret_logging(self):self.mock_run(fail=True)
