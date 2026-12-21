"""The four model families of the strategy comparison, behind one interface.

fit_for(**setting) returns fit(X, y, weight), which returns score(X) -> probability
of the positive class (strategies.Fit). Every model gets the strategy's sample
weights, uses one thread and the same fixed seed. Each grid is ordered simplest
first, because a tie keeps the first setting.

LightGBM reads the categorical features directly. The other three get one column
per category of the training rows. LightGBM, XGBoost and Random Forest handle
missing values themselves; logistic regression gets the training mean plus a
missing flag, and every input is standardized on its training rows.
"""

from __future__ import annotations

import itertools
from typing import Any, Callable, NamedTuple

import numpy as np
import pandas as pd

SEED = 42
PACKAGES = ("lightgbm", "xgboost", "scikit-learn")


class Algorithm(NamedTuple):
    grid: list[dict[str, Any]]
    fit_for: Callable[..., Callable]


def _grid(**values: tuple) -> list[dict[str, Any]]:
    return [dict(zip(values, combination)) for combination in itertools.product(*values.values())]


def one_column_per_category(X: pd.DataFrame) -> pd.DataFrame:
    """Categories are fixed by strategies.design(), so every matrix of a fold gets the same columns."""
    return pd.get_dummies(X, dtype="float64")


def _probability(model, encode: Callable[[pd.DataFrame], pd.DataFrame]) -> Callable[[pd.DataFrame], np.ndarray]:
    def score(rows):
        return model.predict_proba(encode(rows))[:, 1].astype("float64")
    score.model = model  # final.py saves the main algorithm's models
    return score


def lightgbm_fit(min_child_samples: int, num_leaves: int):
    from lightgbm import LGBMClassifier

    def fit(X, y, weight):
        model = LGBMClassifier(min_child_samples=min_child_samples, num_leaves=num_leaves, random_state=SEED,
                               deterministic=True, force_row_wise=True, n_jobs=1, verbosity=-1)
        return _probability(model.fit(X, y, sample_weight=weight), lambda rows: rows)
    return fit


def xgboost_fit(max_depth: int, min_child_weight: int):
    from xgboost import XGBClassifier

    def fit(X, y, weight):
        model = XGBClassifier(max_depth=max_depth, min_child_weight=min_child_weight, learning_rate=0.1,
                              n_estimators=200, tree_method="hist", random_state=SEED, n_jobs=1)
        return _probability(model.fit(one_column_per_category(X), y, sample_weight=weight), one_column_per_category)
    return fit


def random_forest_fit(max_depth: int | None, min_samples_leaf: int):
    from sklearn.ensemble import RandomForestClassifier

    def fit(X, y, weight):
        model = RandomForestClassifier(n_estimators=300, max_depth=max_depth, min_samples_leaf=min_samples_leaf,
                                       random_state=SEED, n_jobs=1)
        return _probability(model.fit(one_column_per_category(X), y, sample_weight=weight), one_column_per_category)
    return fit


def logistic_regression_fit(C: float):
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    def fit(X, y, weight):
        model = make_pipeline(SimpleImputer(add_indicator=True, keep_empty_features=True), StandardScaler(),
                              LogisticRegression(C=C, max_iter=5000, random_state=SEED))
        model.fit(one_column_per_category(X), y, logisticregression__sample_weight=weight)
        return _probability(model, one_column_per_category)
    return fit


ALGORITHMS = {
    "lightgbm": Algorithm(_grid(num_leaves=(7, 15, 31), min_child_samples=(20, 10, 5)), lightgbm_fit),
    "xgboost": Algorithm(_grid(max_depth=(2, 3, 4), min_child_weight=(10, 5, 1)), xgboost_fit),
    "random_forest": Algorithm(_grid(max_depth=(4, 8, None), min_samples_leaf=(20, 10, 5)), random_forest_fit),
    "logistic_regression": Algorithm(_grid(C=(0.01, 0.1, 1, 10)), logistic_regression_fit),
}
