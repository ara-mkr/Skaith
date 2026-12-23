from __future__ import annotations

from collections.abc import Callable

import numpy as np
import numpy.typing as npt

Array = npt.NDArray[np.float64]
Progress = Callable[[float, str], None]
HOLDOUT_FRACTION = 0.20
VALIDATION_FRACTION = 0.25  # of the unsealed part
INITIAL_CASH = 100_000.0
_CURVE_POINTS = 700
STRESS_PERIODS: tuple[tuple[str, str, str], ...] = (
    ("Dot-com crash", "2000-03-24", "2002-10-09"),
    ("Financial crisis", "2007-10-09", "2009-03-09"),
    ("Euro debt scare", "2011-05-02", "2011-10-03"),
    ("2015-16 slump", "2015-08-10", "2016-02-11"),
    ("Q4 2018 selloff", "2018-09-20", "2018-12-24"),
    ("Covid crash", "2020-02-19", "2020-03-23"),
    ("2022 bear market", "2022-01-03", "2022-10-12"),
)
