"""Pack the shape of every market's daily history into site/days.bin.gz.

Usage, from core/: uv run python ../site/tools/days.py <data folder>/history ../site/days.bin.gz

Two bytes a day: log price scaled 0 to 255 within its own market, and that day's move. No prices are published.
"""

import gzip
import json
import struct
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ORDER = "XLU XLP XLV XLI XLB XLF XLY XLE XLK IWM SPY QQQ VNQ EFA EEM DBC GLD IEF TLT BTC_USD ETH_USD SOL_USD".split()
START = pd.Timestamp("1993-01-01", tz="UTC")
head, body = [], b""
for name in ORDER:
    d = pd.read_parquet(Path(sys.argv[1]) / f"{name}.parquet").sort_values("event_time")
    p = np.log(d["close"].to_numpy())
    shape = np.round((p - p.min()) / (p.max() - p.min()) * 255).astype(np.uint8)
    move = np.diff(p, prepend=p[0])
    move = np.round(np.clip(move / (4 * move.std()), -1, 1) * 127).astype(np.int8)
    first, last = ((t - START).days for t in (d["event_time"].iloc[0], d["event_time"].iloc[-1]))
    head.append([name.split("_")[0], len(d), first, last])
    body += np.diff(shape, prepend=0).astype(np.uint8).tobytes() + move.tobytes()
meta = json.dumps(head, separators=(",", ":")).encode()
Path(sys.argv[2]).write_bytes(gzip.compress(struct.pack("<I", len(meta)) + meta + body, 9, mtime=0))
print(sum(h[1] for h in head), "days,", Path(sys.argv[2]).stat().st_size, "bytes")
