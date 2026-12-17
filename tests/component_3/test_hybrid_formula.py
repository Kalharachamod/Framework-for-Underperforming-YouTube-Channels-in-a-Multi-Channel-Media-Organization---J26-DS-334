"""Hybrid formula of the first methodology draft (comparison only). TEST DATA: invented values."""

import pandas as pd
import pytest

from research.component_3.evaluation.hybrid_formula import channel_sizes, hybrid


def test_weight_moves_from_topic_to_diffusion_with_the_size_of_the_source():
    table = pd.DataFrame({"source_channel_id": ["channel:none", "channel:small", "channel:large"],
                          "normalized_diffusion": [0.0, 0.0, 0.0], "topic_similarity": [0.9, 0.9, 0.9]})
    scores = hybrid(table, pd.Series({"small": 3, "large": 2997}), k=3)
    assert scores.tolist() == pytest.approx([0.9, 0.45, 0.0009])     # no commenters: the topic alone makes the score


def test_channel_sizes_count_each_commenter_once():
    comments = pd.DataFrame({"channel_id": ["a", "a", "a", "b"], "author_channel_id": ["x", "x", "y", None]})
    assert channel_sizes(comments).to_dict() == {"a": 2}
