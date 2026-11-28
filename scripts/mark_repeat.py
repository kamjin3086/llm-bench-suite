#!/usr/bin/env python3
"""Confirm that an existing benchmark run was performed with a known specification."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchcore.archive import mark_repeat
from benchcore.base import ROOT, load_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_id')
    parser.add_argument('--spec', required=True, type=Path, help='Explicit specification JSON')
    parser.add_argument('--kind', choices=('quality', 'tool'), help='Mark only the specified track')
    args = parser.parse_args()
    try:
        spec = load_json(args.spec)
        kinds = mark_repeat(ROOT / 'results', ROOT / 'benchmark-history', args.run_id, spec, args.kind)
    except (ValueError, OSError) as exc:
        parser.exit(1, f'错误：{exc}\n')
    print(f'{args.run_id} → {spec["id"]} ({", ".join(kinds)})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
