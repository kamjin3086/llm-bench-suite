#!/usr/bin/env python3
"""Run external tool-eval-bench alongside LLM Bench without changing its 70-case suite.

Shared configuration: ../config.json
Standalone output: ../results/tool-eval-bench/<run-id>/
Requires: Python 3.10+ for this wrapper, tool-eval-bench requires Python >=3.11.

Upstream: https://github.com/SeraphimSerapis/tool-eval-bench (MIT)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'config.json'
RESULTS = ROOT / 'results' / 'tool-eval-bench'
UPSTREAM = 'git+https://github.com/SeraphimSerapis/tool-eval-bench.git'


def read_config():
    if not CONFIG.is_file():
        raise RuntimeError(f'Cannot find shared LLM Bench config: {CONFIG}')
    data = json.loads(CONFIG.read_text(encoding='utf-8'))
    if not isinstance(data.get('model'), dict) or not isinstance(data.get('generation'), dict):
        raise ValueError('config.json requires model and generation objects')
    return data


def command_path(override=None):
    if override:
        path = Path(override).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f'Tool executable does not exist: {path}')
        return str(path)
    path = ROOT / '.tools' / 'tool-eval-bench' / 'bin' / 'tool-eval-bench'
    if path.is_file():
        return str(path)
    installed = shutil.which('tool-eval-bench')
    if installed:
        return installed
    user_bin = Path.home() / '.local' / 'bin' / 'tool-eval-bench'
    if user_bin.is_file():
        return str(user_bin)
    raise RuntimeError(
        'tool-eval-bench not installed. Run `python3 scripts/tool_eval_bridge.py install` first.'
    )


def install(ref=None):
    if sys.version_info < (3, 11):
        raise RuntimeError('Upstream requires Python >=3.11. Run this script using python3.11+.')
    package = UPSTREAM + (f'@{ref}' if ref else '')
    if shutil.which('uv'):
        cmd = ['uv', 'tool', 'install', package]
        print('Installing via uv tool (isolated environment):', package, flush=True)
        return subprocess.call(cmd, cwd=ROOT)
    target = ROOT / '.tools' / 'tool-eval-bench'
    print('uv not installed; using isolated venv:', target, flush=True)
    if not (target / 'bin' / 'python').is_file():
        subprocess.check_call([sys.executable, '-m', 'venv', str(target)], cwd=ROOT)
    return subprocess.call([str(target / 'bin' / 'python'), '-m', 'pip', 'install', package], cwd=ROOT)


def shared_args(config, *, no_think=False):
    model = config['model']
    gen = config['generation']
    url = str(model.get('base_url', '')).strip().rstrip('/')
    if not re.fullmatch(r'https?://[^\s]+', url):
        raise ValueError('Invalid model.base_url in config.json')
    args = ['--base-url', url]
    model_id = str(model.get('id', 'auto')).strip()
    # 'auto' explicitly leaves the choice to tool-eval-bench; JSON mode picks its first.
    if model_id and model_id != 'auto':
        args.extend(['--model', model_id])
    args += ['--backend', 'halogen']  # upstream tool-eval-bench adapter name
    if gen.get('seed') is not None:
        args += ['--seed', str(int(gen['seed']))]
    server_defaults = gen.get('sampling_policy') == 'server-defaults'
    if not server_defaults and gen.get('temperature') is not None:
        args += ['--temperature', str(float(gen['temperature']))]
    if gen.get('timeout_seconds') is not None:
        args += ['--timeout', str(float(gen['timeout_seconds']))]
    effort = str(gen.get('reasoning_effort', '')).strip().lower()
    # The upstream adapter inserts temperature=0 even without the CLI flag.
    # Some server builds treat an explicit null as unset for these sampling fields.
    payload = dict.fromkeys(('temperature', 'top_p', 'top_k', 'min_p')) if server_defaults else {}
    if no_think or effort in ('none', 'off', 'disabled'):
        args.append('--no-think')
    elif effort not in ('', 'default', 'auto'):
        payload['reasoning_effort'] = effort
    if payload:
        args += ['--backend-kwargs', json.dumps(payload, separators=(',', ':'))]
    return args


def child_env(config):
    env = os.environ.copy()
    # Prevent an unrelated tool-eval-bench provider from silently changing the endpoint.
    env['TOOL_EVAL_PROVIDER'] = ''
    env['TOOL_EVAL_BASE_URL'] = str(config['model']['base_url'])
    env['TOOL_EVAL_MODEL'] = str(config['model'].get('id', 'auto'))
    env['TOOL_EVAL_API_KEY'] = str(config['model'].get('api_key', 'none') or '')
    return env


def make_run_id(label=None):
    suffix = dt.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    return f'{label}-{suffix}' if label else suffix


def safe_run_id(value):
    return bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}', value)) and '..' not in value


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def _print_safe_command(cmd):
    # CLI arguments contain no API key; it is passed through the process environment.
    import shlex
    print('Command:', shlex.join(cmd), flush=True)


def run(args):
    cfg = read_config()
    executable = command_path(args.tool_bin)
    common = shared_args(cfg, no_think=args.no_think)
    suite = args.suite
    switches = {
        'smoke': ['--short'],
        'standard': [],
        'hard': ['--hardmode'],
        'zh': ['--locale', 'zh'],
    }[suite]
    run_id = args.run_id or make_run_id(suite)
    if not safe_run_id(run_id):
        raise ValueError('Invalid run ID (letters, digits, dash, underscore, dot only)')
    path = RESULTS / run_id
    if path.exists():
        raise FileExistsError(f'Run already exists; will not overwrite: {path}')
    result_file = path / 'result.json'
    cmd = [executable, 'run', '--json-file', str(result_file), *common, *switches]
    if args.trials != 1:
        cmd += ['--trials', str(args.trials)]
    if args.no_warmup:
        cmd.append('--no-warmup')
    if args.preview:
        _print_safe_command(cmd)
        print(f'Would store a run under: {path}')
        return 0

    path.mkdir(parents=True)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    snap = {
        'bridge_schema': 'llm-bench.tool-eval-bridge.v1',
        'run_id': run_id,
        'status': 'running',
        'suite': suite,
        'started_at': now,
        'model_label': cfg['model'].get('label', ''),
        'model_id': cfg['model'].get('id', 'auto'),
        'base_url': cfg['model']['base_url'],
        'generation': cfg['generation'],
        'no_think_override': args.no_think,
        'trials': args.trials,
        'command': cmd,
        'external_tool': 'tool-eval-bench',
        'note': 'Separate tool-call score; not part of LLM Bench 70-case score.'
    }
    dump(path / 'manifest.json', snap)
    t0 = time.monotonic()
    print(f'Run directory: {path}', flush=True)
    print(f'Run suite: {suite} | model: {snap["model_id"]}', flush=True)
    print('Progress log:', path / 'run.log', flush=True)
    print('Note: upstream writes its own SQLite/Markdown artifacts inside this run directory.', flush=True)
    # Use the run folder as working directory; upstream writes runs/ and data/ relative to cwd.
    with (path / 'run.log').open('w', encoding='utf-8') as f:
        try:
            code = subprocess.call(cmd, cwd=path, env=child_env(cfg), stdout=f, stderr=subprocess.STDOUT)
        except KeyboardInterrupt:
            code = 130
            print('Interrupted; partial upstream artifacts remain in the run folder.', flush=True)
        except OSError as e:
            f.write(f'Failed to start: {e}\n')
            code = 1
    response = None
    if result_file.is_file():
        try:
            response = json.loads(result_file.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as e:
            print(f'WARNING: Invalid result.json: {e}', file=sys.stderr)
    upstream_error = response.get('error') if isinstance(response, dict) else None
    ok = code == 0 and isinstance(response, dict) and response.get('final_score') is not None and not upstream_error
    summary = {
        'bridge_schema': 'llm-bench.tool-eval-summary.v1',
        'status': 'finished' if ok else 'failed',
        'run_id': run_id,
        'suite': suite,
        'model_label': snap['model_label'],
        'model_id': snap['model_id'],
        'exit_code': code,
        'elapsed_seconds': round(time.monotonic() - t0, 2),
        'finished_at': dt.datetime.now(dt.timezone.utc).isoformat(),
        'final_score': response.get('final_score') if isinstance(response, dict) else None,
        'total_scenarios': response.get('total_scenarios') if isinstance(response, dict) else None,
        'rating': response.get('rating') if isinstance(response, dict) else None,
        'safety_warnings': response.get('safety_warnings') if isinstance(response, dict) else None,
        'tool_eval_bench_version': response.get('tool_eval_bench_version') if isinstance(response, dict) else None,
        'upstream_run_id': response.get('run_id') if isinstance(response, dict) else None,
        'upstream_error': upstream_error,
        'files': {'result': 'result.json', 'log': 'run.log', 'upstream_db': 'data/benchmarks.sqlite', 'upstream_reports': 'runs/'},
    }
    dump(path / 'summary.json', summary)
    snap['status'] = summary['status']
    snap['finished_at'] = summary['finished_at']
    dump(path / 'manifest.json', snap)
    print(f'Status: {summary["status"]} | score: {summary["final_score"]} | cases: {summary["total_scenarios"]}', flush=True)
    if summary['safety_warnings']:
        print(f'Safety warnings: {len(summary["safety_warnings"])}', flush=True)
    if not ok:
        print('See log:', path / 'run.log', file=sys.stderr)
        if upstream_error:
            print('Upstream error:', upstream_error, file=sys.stderr)
    print('Summary:', path / 'summary.json', flush=True)
    return 0 if ok else (code or 1)


def probe(args):
    cfg = read_config()
    exe = command_path(args.tool_bin)
    cmd = [exe, 'probe', *shared_args(cfg, no_think=args.no_think)]
    if args.check_tools:
        cmd.append('--check-tools')
    _print_safe_command(cmd)
    return subprocess.call(cmd, cwd=ROOT, env=child_env(cfg))


def check(args):
    cfg = read_config()
    exe = command_path(args.tool_bin)
    print('Executable:', exe)
    print('Endpoint:', cfg['model']['base_url'])
    print('Model:', cfg['model'].get('id', 'auto'))
    print('Thinking:', cfg['generation'].get('reasoning_effort', 'default'))
    _print_safe_command([exe, 'run', '--short', *shared_args(cfg)])
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description='Standalone tool-eval-bench integration for LLM Bench')
    sub = p.add_subparsers(dest='action', required=True)
    i = sub.add_parser('install', help='Install upstream in isolated uv tool or .tools venv')
    i.add_argument('--ref', help='Optional upstream commit/tag to pin for reproducibility')
    for name in ('check', 'probe', 'run'):
        x = sub.add_parser(name)
        x.add_argument('--tool-bin', help='Override path to tool-eval-bench executable')
        if name != 'check':
            x.add_argument('--no-think', action='store_true', help='Explicitly disable reasoning for this run/probe')
        if name == 'probe':
            x.add_argument('--check-tools', action='store_true', help='Verify structured tool_calls parsing')
        if name == 'run':
            x.add_argument('--suite', choices=('smoke', 'standard', 'hard', 'zh'), default='smoke')
            x.add_argument('--run-id', help='Optional output folder name')
            x.add_argument('--trials', type=int, default=1, help='Repeat scenario trials (default 1)')
            x.add_argument('--no-warmup', action='store_true')
            x.add_argument('--preview', action='store_true', help='Print command without creating files')
    a = p.parse_args(argv)
    try:
        if a.action == 'install':
            if a.ref and not re.fullmatch(r'[A-Za-z0-9._/-]{1,100}', a.ref):
                raise ValueError('Invalid --ref tag or commit syntax')
            return install(a.ref)
        if a.action == 'check':
            return check(a)
        if a.action == 'probe':
            return probe(a)
        if a.action == 'run':
            if not 1 <= a.trials <= 20:
                raise ValueError('--trials must be between 1 and 20')
            return run(a)
    except (RuntimeError, OSError, ValueError, json.JSONDecodeError) as ex:
        print(f'ERROR: {ex}', file=sys.stderr)
        return 1
    return 1


if __name__ == '__main__':
    sys.exit(main())
