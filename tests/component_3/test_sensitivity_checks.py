"""Tests for the sensitivity checks. TEST DATA: the synthetic snapshot of test_evaluation.py; never real data."""

from research.component_3.evaluation import sensitivity_checks as sc
from tests.component_3.test_evaluation import sid, ticking  # noqa: F401  (fixtures)


def test_sensitivity_checks_cover_every_setting_and_compare_with_the_default(sid):  # noqa: F811
    tables, meta = sc.run(sid, sc.SensitivityConfig(significance_samples=9))
    f = tables["filter_sensitivity"].set_index("setting")
    assert list(f.index) == [label for label, _ in sc.FILTER_SETTINGS]
    assert f.loc["default", "same_as_default"] and f.loc["default", "jaccard_with_default"] == 1
    assert f["share_removed"].between(0, 1).all()
    s = tables["score_sensitivity"]
    assert len(s) == len(sc.ALPHAS) + len(sc.KS) and s["default"].sum() == 2
    ref = s[(s["parameter"] == "alpha") & s["default"]].iloc[0]
    assert ref["mean_spearman_with_default"] > 0.999 and ref["same_top_pick"] == ref["sources"]
    assert (s["top_pick_significant"] <= s["sources"]).all()
