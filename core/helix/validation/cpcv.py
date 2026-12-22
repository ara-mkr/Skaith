"""Purged + embargoed K-fold and Combinatorial Purged Cross-Validation (CPCV)."""

from __future__ import annotations

import itertools
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import numpy.typing as npt


@dataclass(frozen=True, slots=True)
class FoldSplit:
    """Single purged and embargoed train/test index split."""

    train_indices: npt.NDArray[np.int64]
    test_indices: npt.NDArray[np.int64]
    test_groups: tuple[int, ...]


def _purge_and_embargo(
    n_samples: int,
    test_mask: npt.NDArray[np.bool_],
    label_starts: Sequence[datetime],
    label_ends: Sequence[datetime],
    embargo_size: int,
) -> npt.NDArray[np.int64]:
    test_idx = np.flatnonzero(test_mask)
    if test_idx.size == 0:
        return np.arange(n_samples, dtype=np.int64)

    # Identify contiguous test intervals and apply purge + post-test embargo.
    keep = ~test_mask.copy()
    test_intervals: list[tuple[datetime, datetime]] = []
    for idx in test_idx:
        test_intervals.append((label_starts[int(idx)], label_ends[int(idx)]))

    # Merge overlapping test intervals for O(N * K) speed where K is contiguous blocks.
    test_intervals.sort(key=lambda pair: pair[0])
    merged: list[tuple[datetime, datetime]] = []
    for start, end in test_intervals:
        if not merged or start > merged[-1][1]:
            merged.append((start, end))
        elif end > merged[-1][1]:
            merged[-1] = (merged[-1][0], end)

    for i in range(n_samples):
        if not keep[i]:
            continue
        s_i = label_starts[i]
        e_i = label_ends[i]
        for t_start, t_end in merged:
            if s_i <= t_end and e_i >= t_start:
                keep[i] = False
                break

    if embargo_size > 0:
        # Apply embargo immediately after each contiguous block of test indices.
        in_test = False
        for i in range(n_samples):
            if test_mask[i]:
                in_test = True
            elif in_test:
                end_emb = min(n_samples, i + embargo_size)
                keep[i:end_emb] = False
                in_test = False

    return np.flatnonzero(keep).astype(np.int64)


def purged_kfold_splits(
    label_starts: Sequence[datetime],
    label_ends: Sequence[datetime],
    *,
    n_splits: int = 5,
    embargo_pct: float = 0.01,
) -> Iterator[FoldSplit]:
    """Yield purged and embargoed K-fold splits (Lopez de Prado)."""
    n_samples = len(label_starts)
    if n_samples != len(label_ends):
        raise ValueError("label_starts and label_ends must have the same length")
    if n_splits < 2 or n_splits > n_samples:
        raise ValueError("n_splits must be between 2 and len(samples)")

    embargo_size = int(np.ceil(n_samples * max(0.0, embargo_pct)))
    bounds = np.array_split(np.arange(n_samples), n_splits)
    for group_id, test_indices in enumerate(bounds):
        test_mask = np.zeros(n_samples, dtype=bool)
        test_mask[test_indices] = True
        train_indices = _purge_and_embargo(
            n_samples,
            test_mask,
            label_starts,
            label_ends,
            embargo_size,
        )
        yield FoldSplit(
            train_indices=train_indices,
            test_indices=test_indices.astype(np.int64),
            test_groups=(group_id,),
        )


def combinatorial_purged_kfold_splits(
    label_starts: Sequence[datetime],
    label_ends: Sequence[datetime],
    *,
    n_groups: int = 6,
    n_test_groups: int = 2,
    embargo_pct: float = 0.01,
) -> Iterator[FoldSplit]:
    """Yield all C(n_groups, n_test_groups) purged & embargoed CPCV splits."""
    n_samples = len(label_starts)
    if n_samples != len(label_ends):
        raise ValueError("label_starts and label_ends must have the same length")
    if not 1 <= n_test_groups < n_groups <= n_samples:
        raise ValueError("Require 1 <= n_test_groups < n_groups <= len(samples)")

    embargo_size = int(np.ceil(n_samples * max(0.0, embargo_pct)))
    groups = np.array_split(np.arange(n_samples), n_groups)

    for combo in itertools.combinations(range(n_groups), n_test_groups):
        test_mask = np.zeros(n_samples, dtype=bool)
        for g in combo:
            test_mask[groups[g]] = True
        test_indices = np.flatnonzero(test_mask).astype(np.int64)
        train_indices = _purge_and_embargo(
            n_samples,
            test_mask,
            label_starts,
            label_ends,
            embargo_size,
        )
        yield FoldSplit(
            train_indices=train_indices,
            test_indices=test_indices,
            test_groups=combo,
        )
