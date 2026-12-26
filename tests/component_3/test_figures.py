"""Paper figures: every figure is drawn from its table, and missing tables are skipped, not fatal."""

import pandas as pd

from research.component_3 import figures


def _tables() -> dict[str, pd.DataFrame]:
    ranking = pd.DataFrame({"method": ["Bridge score 2.1", "PPR", "Shared commenters"], "mrr": [0.69, 0.68, 0.70]})
    return {
        "significant_pairs": pd.DataFrame({"pair": ["A – B", "C – D"], "shared_commenters": [50, 20],
                                           "expected_shared": [10.0, 5.0], "z_score": [9.0, 4.0],
                                           "q_value": [0.01, 0.02]}),
        "hidden_links": ranking,
        "forward_all": ranking,
        "fake_accounts_by_method": pd.DataFrame({"method": ["Bridge score 2.1", "PPR"], "naive 5": [12.0, 12.0],
                                                 "single_account 1": [4.8, 1.4], "stealthy 5": [2.8, 1.8],
                                                 "stealthy 20": [1.5, 1.5]}),
        "pair_growth_predictors": pd.DataFrame({"predictor": ["bridge", "shared"], "spearman": [0.69, 0.72],
                                                "spearman_low": [0.56, 0.59], "spearman_high": [0.80, 0.82]}),
        "sparse_data_spearman": pd.DataFrame({"method": ["Bridge score 2.1", "PPR"], 0.25: [0.72, 0.85],
                                              0.5: [0.83, 0.91]}),
        "sensitivity_filter": pd.DataFrame({"setting": ["default", "burst 5 s"], "significant_pairs": [11, 10],
                                            "jaccard_with_default": [1.0, 0.91]}),
    }


def test_draw_all_writes_png_and_pdf_per_figure(tmp_path):
    files = figures.draw_all(_tables(), tmp_path)
    assert len(files) == 14
    assert all(f.is_file() and f.stat().st_size > 0 for f in files)
    assert {f.suffix for f in files} == {".png", ".pdf"}


def test_missing_tables_are_skipped(tmp_path):
    tables = _tables()
    files = figures.draw_all({"hidden_links": tables["hidden_links"]}, tmp_path)
    assert [f.name for f in files] == ["fig_hidden_links.png", "fig_hidden_links.pdf"]
    assert figures.draw_all({}, tmp_path / "empty") == []
