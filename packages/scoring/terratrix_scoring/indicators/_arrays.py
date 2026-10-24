"""Array helpers shared by the indicator modules.

Every function works on the last axis and broadcasts over any leading axes,
so the pipeline can pass a whole block of pixels at once.
"""

from __future__ import annotations

import warnings

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]


def as_float(values: npt.ArrayLike) -> FloatArray:
    return np.asarray(values, dtype=np.float64)


def complete(values: FloatArray) -> BoolArray:
    """True where a series along the last axis has no missing (NaN) values."""
    return np.asarray(~np.isnan(values).any(axis=-1))


def run_lengths(mask: BoolArray) -> npt.NDArray[np.int64]:
    """Length of the run of True values ending at each position of the last axis.

    [T, T, F, T] -> [1, 2, 0, 1]
    """
    idx = np.arange(mask.shape[-1])
    last_false = np.maximum.accumulate(np.where(mask, -1, idx), axis=-1)
    return np.asarray(np.where(mask, idx - last_false, 0), dtype=np.int64)


def longest_run(mask: BoolArray) -> npt.NDArray[np.int64]:
    if mask.shape[-1] == 0:
        return np.zeros(mask.shape[:-1], dtype=np.int64)
    return np.asarray(run_lengths(mask).max(axis=-1), dtype=np.int64)


def count_runs(mask: BoolArray, min_length: int) -> npt.NDArray[np.int64]:
    """Number of runs of True values at least `min_length` long.

    Runs cut off by either end of the series are counted at their visible length.
    """
    lengths = run_lengths(mask)
    nxt = np.concatenate([mask[..., 1:], np.zeros_like(mask[..., :1])], axis=-1)
    run_ends = mask & ~nxt
    return np.asarray((run_ends & (lengths >= min_length)).sum(axis=-1), dtype=np.int64)


def nanmean(values: FloatArray) -> FloatArray:
    """Mean over the last axis ignoring NaN; all-NaN series give NaN without a warning."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.asarray(np.nanmean(values, axis=-1), dtype=np.float64)


def nanpercentile(values: FloatArray, q: float) -> FloatArray:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.asarray(np.nanpercentile(values, q, axis=-1), dtype=np.float64)
