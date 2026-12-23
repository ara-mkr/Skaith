"""Fail when the packaged app needs a Microsoft C++ library it does not bring along.

The build machine has them all installed, so a missing one would only show on a user's computer.
"""

import re
import sys
from pathlib import Path

import pefile

app = Path(sys.argv[1])
files = [p for p in app.rglob("*") if p.suffix.lower() in {".dll", ".pyd", ".exe"}]
shipped = {p.name.lower() for p in files}
separate = re.compile(r"(msvcp|vcruntime|vcomp|concrt|vccorlib)\d+.*\.dll")
missing = set()
for path in files:
    with pefile.PE(str(path), fast_load=True) as pe:
        pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
            name = entry.dll.decode("ascii", "replace").lower()
            if separate.fullmatch(name) and name not in shipped:
                missing.add(f"{name} (needed by {path.name})")
if missing:
    sys.exit("Missing from the app: " + ", ".join(sorted(missing)))
print(f"libraries: {len(files)} files checked, nothing missing")
