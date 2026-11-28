#!/usr/bin/env python3
"""Install/verify benchmark Skill for Pi, without touching existing user Skills.

Project copy is included in the ZIP; --global enables use from other cwd paths.
"""
from __future__ import annotations
import argparse
import filecmp
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'skills/benchmark/SKILL.md'
PROJECT=ROOT/'.pi/skills/benchmark/SKILL.md'
GLOBAL=Path.home()/'.pi/agent/skills/benchmark/SKILL.md'

def main(argv=None):
    p=argparse.ArgumentParser(description='Verify or install the unified Pi benchmark Skill')
    p.add_argument('--global',dest='global_',action='store_true',help='Add the Skill to ~/.pi/agent/skills/benchmark/')
    p.add_argument('--force',action='store_true',help='Replace an existing different Skill (backup first)')
    a=p.parse_args(argv)
    if not SOURCE.is_file():
        print('Missing visible Skill source:',SOURCE,file=sys.stderr);return 1
    project_ok=PROJECT.is_file() and filecmp.cmp(SOURCE,PROJECT,shallow=False)
    print('Visible Skill:',SOURCE)
    print('Project Pi Skill:',PROJECT, 'OK' if project_ok else 'NEEDS INSTALL')
    if not a.global_ and project_ok:
        print('Ready. Start `pi` from the project root, then `/skill:benchmark` (or `/reload`).')
        return 0
    dest=GLOBAL if a.global_ else PROJECT
    if dest.exists() and not filecmp.cmp(SOURCE,dest,shallow=False):
        if not a.force:
            print(f'EXISTS with different content: {dest}. Use --force to back it up and replace.',file=sys.stderr)
            return 2
        backup=dest.with_suffix('.md.bak')
        if backup.exists():
            import datetime
            backup=dest.with_name('SKILL.md.bak-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
        shutil.copy2(dest,backup)
        print('Backup:',backup)
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(SOURCE,dest)
    print('Installed:',dest)
    print('Use `/reload` in a running Pi session, or start a new session.')
    return 0

if __name__=='__main__':raise SystemExit(main())
