"""Time-based train / validation / test split by published_at, with an embargo.

A video's age-a label is known only when its window closes, at published_at + a + 1
days. Training videos must have closed before validation starts, and validation
videos before the test period starts; videos in between are the embargo and are
not used. Nothing is shuffled.

Both boundaries are midnights in Asia/Colombo, chosen so that the rows left after
the embargo are as close as possible to 60/20/20. Only publish dates are used for
that choice, never labels.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import pandas as pd

FRACTIONS = (0.6, 0.2, 0.2)
PARTS = ("train", "validation", "test")
COLOMBO = "+05:30"


class Split(NamedTuple):
    validation_start: pd.Timestamp
    test_start: pd.Timestamp
    window: pd.Timedelta  # from publication to the close of the label window

    @property
    def train_end(self) -> pd.Timestamp:
        """Training videos were published strictly before this time."""
        return self.validation_start - self.window

    @property
    def validation_end(self) -> pd.Timestamp:
        return self.test_start - self.window

    def assign(self, published_at: pd.Series) -> pd.Series:
        """train, validation, test or embargo for each publish time."""
        return pd.Series(np.select(
            [published_at < self.train_end,
             (published_at >= self.validation_start) & (published_at < self.validation_end),
             published_at >= self.test_start], PARTS, "embargo"), index=published_at.index)


def choose_split(published_at: pd.Series, horizon: int, fractions=FRACTIONS) -> Split:
    """The pair of Asia/Colombo midnights whose retained rows are closest to the fractions."""
    window = pd.Timedelta(days=horizon + 1)
    times = np.sort(published_at.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy(dtype="datetime64[ns]"))
    local = published_at.dt.tz_convert(COLOMBO)
    midnights = pd.date_range(local.min().normalize(), local.max().normalize(), freq="D")
    count = {m: int(np.searchsorted(times, m.tz_convert("UTC").tz_localize(None).to_datetime64())) for m in midnights}
    best, best_error = None, np.inf
    for v in midnights:
        for t in midnights:
            if v - window not in count or t - window <= v:
                continue
            sizes = np.array([count[v - window], count[t - window] - count[v], len(times) - count[t]])
            if (sizes == 0).any():
                continue
            error = float(((sizes / sizes.sum() - np.array(fractions)) ** 2).sum())
            if error < best_error:
                best, best_error = Split(v.tz_convert("UTC"), t.tz_convert("UTC"), window), error
    if best is None:
        raise ValueError("the publish dates are too short for a split with two embargoes")
    return best
