"""Tests for the paper-table rebuild. TEST DATA: the synthetic snapshot of test_evaluation.py and invented
tables; never real data."""

import json

import pandas as pd
import pytest

from research.component_3 import reproduce as rp
from research.component_3.evaluation import experiment_store as store
from tests.component_3.test_evaluation import sid, ticking  # noqa: F401  (fixtures)


def _pair_run(snapshot):
    tables = {"predictors": pd.DataFrame({"predictor": ["shared", "bridge"], "spearman": [0.7, 0.6]}),
              "hypotheses": pd.DataFrame({"hypothesis": ["H1"], "value": [0.2], "supported": [True]}),
              "pairs": pd.DataFrame({"channel_a": ["A"], "channel_b": ["B"], "new_shared": [3]})}
    return store.save(snapshot, "pair_growth", "pair-test", tables, {"version": "1.0"})


def test_tables_are_rebuilt_from_stored_runs_with_provenance(sid, tmp_path):  # noqa: F811
    _pair_run(sid)
    tables, metas = rp.build(sid, {"pair_growth": ("pair-test", "evaluation.pair_growth")})
    assert set(tables) == {"pair_growth_predictors", "pair_growth_hypotheses"}
    assert metas["pair_growth"]["provenance"]["python"]
    out = rp.write(tables, metas, sid, tmp_path)
    text = out.read_text(encoding="utf-8")
    assert "`pair-test`" in text and "| shared | 0.700 |" in text
    assert (tmp_path / "pair_growth_predictors.csv").is_file()


def test_a_changed_table_or_a_missing_run_is_refused(sid):  # noqa: F811
    path = _pair_run(sid)
    with pytest.raises(rp.ReproduceError, match="not found"):
        rp.build(sid, {"pair_growth": ("pair-missing", "x")})
    meta = json.loads((path / store.RUN_FILE).read_text(encoding="utf-8"))
    meta["table_sha256"]["predictors"] = "0" * 64
    (path / store.RUN_FILE).write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(rp.ReproduceError, match="checksum"):
        rp.build(sid, {"pair_growth": ("pair-test", "x")})


def test_commands_list_every_paper_run(capsys):
    assert rp.main(["--commands"]) == 0
    printed = capsys.readouterr().out
    assert all(eid in printed for eid, _ in rp.PAPER_RUNS.values())
