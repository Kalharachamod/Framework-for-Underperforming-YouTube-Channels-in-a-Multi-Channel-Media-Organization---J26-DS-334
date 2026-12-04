"""Offline regressions for public Colab sources; never load a model or dataset."""
import ast
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[2] / 'research/component_2/feasibility_experiment/colab'

def load_cache_helper():
    tree=ast.parse((SOURCE/'component2_corrective_experiment.py').read_text())
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='local_snapshot')
    scope={'Path':Path}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'cache_helper','exec'),scope)
    return scope['local_snapshot']

class ColabSourceTests(unittest.TestCase):
    def test_partial_cached_repository_does_not_require_unused_files(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/('a'*40);folder.mkdir()
            for n in ['config.json','model.safetensors','tokenizer.json']:(folder/n).write_text('fixture')
            hub=types.SimpleNamespace(hf_hub_download=Mock(return_value=str(folder/'config.json')),snapshot_download=Mock(side_effect=AssertionError('Unexpected network download')))
            with patch.dict(sys.modules,{'huggingface_hub':hub}):
                got=load_cache_helper()('example/model','a'*40,['config.json','model.safetensors','tokenizer.json'],['*.json','*.safetensors'])
            self.assertEqual(got,str(folder));hub.snapshot_download.assert_not_called()

    def test_missing_required_asset_uses_filtered_download(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/('b'*40);folder.mkdir();(folder/'config.json').write_text('fixture')
            def download(*args,**kwargs):
                self.assertFalse(kwargs['local_files_only']);self.assertEqual(kwargs['allow_patterns'],['config.json','model.safetensors'])
                (folder/'model.safetensors').write_text('fixture');return str(folder)
            hub=types.SimpleNamespace(hf_hub_download=Mock(return_value=str(folder/'config.json')),snapshot_download=Mock(side_effect=download))
            with patch.dict(sys.modules,{'huggingface_hub':hub}),contextlib.redirect_stdout(io.StringIO()):
                got=load_cache_helper()('example/model','b'*40,['config.json','model.safetensors'],['config.json','model.safetensors'])
            self.assertEqual(got,str(folder));self.assertEqual(hub.snapshot_download.call_count,1)

    def test_wrong_cached_revision_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/('c'*40);folder.mkdir();(folder/'config.json').write_text('fixture')
            hub=types.SimpleNamespace(hf_hub_download=Mock(return_value=str(folder/'config.json')),snapshot_download=Mock())
            with patch.dict(sys.modules,{'huggingface_hub':hub}),self.assertRaisesRegex(ValueError,'revision'):
                load_cache_helper()('example/model','d'*40,['config.json'],['config.json'])

    def test_public_notebook_has_no_saved_outputs(self):
        notebook=json.loads((SOURCE/'Component2_XLMR_Experiment.ipynb').read_text())
        for cell in notebook['cells']:
            if cell['cell_type']=='code':
                self.assertEqual(cell['outputs'],[]);self.assertIsNone(cell['execution_count'])
                compile(''.join(cell['source']),'notebook-cell','exec')

if __name__=='__main__':unittest.main()
