#!/usr/bin/env python3
"""Delete SML files of this project, for example the old file after a rename (the build may not run `rm`).

Run from the project root: drop_sml.py "<path>" ["<path>" ...]. Only .yml files in datasets/, dimensions/, metrics/
and calculations/.
"""
import pathlib
import sys

root = pathlib.Path.cwd().resolve()
if not (root / "catalog.yml").is_file() or not sys.argv[1:]:
    sys.exit(__doc__)
files = [(root / a).resolve() for a in sys.argv[1:]]
for f in files:
    if root not in f.parents or f.relative_to(root).parts[0] not in ("datasets", "dimensions", "metrics", "calculations") or f.suffix != ".yml" or not f.is_file():
        sys.exit(f"refused, nothing deleted: {f}")
for f in files:
    f.unlink()
    print(f"deleted {f.relative_to(root)}")
