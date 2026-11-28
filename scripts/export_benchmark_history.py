#!/usr/bin/env python3
"""Export reviewed, final benchmark results for the Git-tracked history."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchcore.archive import publish
from benchcore.base import safe_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_id', nargs='+', help='Explicit run IDs to export; only tracks with final scores are written')
    args = parser.parse_args()
    if not all(safe_id(rid) for rid in args.run_id):
        parser.error('Invalid run ID; use a name from results, not a path')
    missing = False
    for rid in dict.fromkeys(args.run_id):
        paths = publish(ROOT / 'results', ROOT / 'benchmark-history', rid)
        for path in paths:
            print(path.relative_to(ROOT))
        if not paths:
            print(f'{rid}: no finished track with a final score; skipped', file=sys.stderr)
            missing = True
    return int(missing)


if __name__ == '__main__':
    raise SystemExit(main())
