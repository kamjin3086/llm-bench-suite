"""Read-only projections of local quality and tool-eval artifacts for the dashboard."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from .base import CATEGORIES, load_json, safe_id, save_json
from .repeats import assign, assignment, matches_model, validate_spec

MAX_COMPARE = 6
TRACKS = ('quality', 'tool')
HISTORY_SCHEMA = 'llm-bench.history.v1'


def _object(path):
    try:
        data = load_json(path)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _map(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def _score(value):
    return value if type(value) in (int, float) and 0 <= value <= 100 else None


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _ids(value):
    return sorted(value) if value and isinstance(value, list) and all(isinstance(x, str) for x in value) else None


def _scope(*parts):
    if any(part is None for part in parts):
        return None
    raw = json.dumps(parts, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(raw).hexdigest()


def _bucket(root, kind):
    return root if kind == 'quality' else root / 'tool-eval-bench'


def _quality_protocol(folder, manifest, scope):
    config = _map(manifest.get('config'))
    generation, agent = (_map(config.get(key)) for key in ('generation', 'agent'))
    if not generation or not agent:
        return None
    files = (folder / 'judge').glob('session-batch-*.metadata.json')
    judges = sorted({str(_object(file).get('model_label') or '') for file in files if not file.is_symlink()})
    if judges:
        judge = ('session', judges) if not {'', 'unidentified'}.intersection(judges) else None
    else:
        configured = _map(config.get('judge'))
        judge = ('configured', configured.get('provider'), configured.get('model'), configured.get('thinking')) \
            if configured.get('enabled') and configured.get('provider') and configured.get('model') else None
    return _scope(scope, {'sampling_policy': 'client', **generation}, agent, judge)


def _artifact(root, kind, rid, detail):
    bucket = _bucket(root, kind)
    folder = bucket / rid
    # Output archives are direct children, not arbitrary symlink targets.
    if bucket.is_symlink() or folder.is_symlink():
        return None

    def read(name):
        file = folder / name
        return {} if file.is_symlink() else _object(file)

    manifest = read('manifest.json')
    if kind == 'quality':
        if not manifest:
            return None
        snapshot = read('results.json')
        totals = _map(snapshot.get('summary'))
        current = manifest.get('status')
        published = bool(snapshot) and (not current or current == snapshot.get('status'))
        report = folder / 'report.html'
        track = {
            'suite': manifest.get('suite'), 'status': current,
            'score': _score(totals.get('overall')) if published else None,
            'total': _count(totals.get('total')) if published else _count(len(_list(manifest.get('case_ids')))),
            'scored': _count(totals.get('scored')) if published else None,
            'pending': _count(totals.get('pending')) if published else None,
            'errors': _count(totals.get('errors')) if published else None,
            'report': f'/report/{rid}' if report.is_file() and not report.is_symlink() else None,
        }
        if detail:
            categories = _map(totals.get('categories')) if published else {}
            track['categories'] = [
                {'id': key, 'label': label, 'score': _score(item.get('score')),
                 'scored': _count(item.get('scored')), 'total': _count(item.get('total'))}
                for key, (label, _) in CATEGORIES.items() if (item := _map(categories.get(key)))
            ]
            track['scope'] = _scope(track['suite'], manifest.get('suite_sha256') or None, _ids(manifest.get('case_ids')))
        label = manifest.get('label')
        model_id = manifest.get('model_id')
        spec = assignment(root, kind, rid, model_id)
        if (detail or spec) and current == 'finished':
            scope = _scope(track['suite'], manifest.get('suite_sha256') or None, _ids(manifest.get('case_ids')))
            if track['total'] == track['scored'] == 70 and track['errors'] == track['pending'] == 0:
                track['repeat_protocol'] = _quality_protocol(folder, manifest, scope)
    else:
        summary = read('summary.json')
        if not (manifest or summary):
            return None
        current = summary.get('status') or manifest.get('status')
        warnings = summary.get('safety_warnings')
        track = {
            'suite': summary.get('suite') or manifest.get('suite'), 'status': current,
            'score': _score(summary.get('final_score')) if current == 'finished' else None,
            'total': _count(summary.get('total_scenarios')),
            'version': summary.get('tool_eval_bench_version'), 'trials': _count(manifest.get('trials')),
            'rating': summary.get('rating'),
            'warning_count': len(warnings) if isinstance(warnings, list) else _count(warnings),
            'elapsed_seconds': elapsed if type(elapsed := summary.get('elapsed_seconds')) in (int, float)
            and 0 <= elapsed < math.inf else None,
        }
        spec = assignment(root, kind, rid, summary.get('model_id') or manifest.get('model_id'))
        if detail or (spec and current == 'finished'):
            result = read('result.json') if current == 'finished' else {}
            scores = _map(result.get('scores'))
            config = _map(result.get('config'))
            track['categories'] = [
                {'id': item['category'], 'label': item.get('label') or item['category'],
                 'score': _score(item.get('percent')), 'passed': _count(item.get('pass_count')),
                 'partial': _count(item.get('partial_count')), 'failed': _count(item.get('fail_count'))}
                for item in _list(scores.get('category_scores'))
                if isinstance(item, dict) and isinstance(item.get('category'), str)
            ]
            track['scope'] = _scope(track['suite'], track['version'], track['trials'],
                                    _ids(config.get('scenario_ids')), config.get('alpha'),
                                    config.get('weight_by_difficulty'))
            if current == 'finished' and track['total'] == len(_list(config.get('scenario_ids'))):
                generation = _map(manifest.get('generation'))
                track['repeat_protocol'] = _scope(track['scope'],
                    {'sampling_policy': 'client', **generation} if generation else None,
                    manifest.get('no_think_override'), config.get('backend'),
                    {key: config.get(key) for key in ('temperature', 'seed', 'max_turns', 'concurrency', 'error_rate', 'extra_params')})
            if not detail:
                track.pop('categories', None)
                track.pop('scope', None)
        label = summary.get('model_label') or manifest.get('model_label')
        model_id = summary.get('model_id') or manifest.get('model_id')
    if spec:
        track['repeat_spec'] = spec
    return {
        'run_id': rid, 'model_id': model_id, 'label': label,
        'started_at': manifest.get('started_at') or (summary.get('finished_at') if kind == 'tool' else None),
        kind: track,
    }


def _pair(quality, tool):
    # Never join by model name alone, nor attach a same-ID experiment for a different model/label.
    return (quality and tool and quality['model_id'] and quality['model_id'] == tool['model_id']
            and quality['label'] == tool['label'])


def _published(root, history, kind, rid, detail):
    if history is None:
        return None
    saved = _object(history / kind / f'{rid}.json')
    track = saved.get(kind)
    if (saved.get('schema') != HISTORY_SCHEMA or saved.get('run_id') != rid
            or not isinstance(track, dict) or track.get('status') != 'finished'
            or _score(track.get('score')) is None):
        return None
    track.pop('report', None)  # Git history never links to a raw report.
    stored = track.pop('repeat_spec', None)
    if stored:
        try:
            stored = validate_spec(stored)
        except ValueError:
            stored = None
    spec = assignment(root, kind, rid, saved.get('model_id')) or stored
    if matches_model(spec, saved.get('model_id')):
        track['repeat_spec'] = spec
    if not detail:
        track.pop('categories', None)
        track.pop('scope', None)
    return {key: saved.get(key) for key in ('run_id', 'model_id', 'label', 'started_at')} | {kind: track}


def publish(root: Path, history: Path, rid: str):
    """Explicitly snapshot only final scores, never raw manifests or response files."""
    if not safe_id(rid):
        raise ValueError(f'Invalid run ID: {rid}')
    paths = []
    for kind in TRACKS:
        row = _artifact(root, kind, rid, detail=True)
        if not row:
            continue
        track = row[kind]
        if track['status'] != 'finished' or track['score'] is None:
            continue
        track.pop('report', None)
        path = history / kind / f'{rid}.json'
        save_json(path, {'schema': HISTORY_SCHEMA, **row})
        paths.append(path)
    return paths


def mark_repeat(root, history, rid, spec, kind=None):
    if not safe_id(rid):
        raise ValueError('运行 ID 无效。')
    spec = validate_spec(spec)
    records = {k: row for k in ((kind,) if kind else TRACKS)
               if (row := _artifact(root, k, rid, detail=False) or _published(root, history, k, rid, detail=False))}
    if not records or any(not matches_model(spec, row['model_id']) for row in records.values()):
        raise ValueError('评测记录不存在或 API 模型 ID 不匹配；必要时用 --kind 指定类型。')
    if len(records) == 2 and not _pair(records['quality'], records['tool']):
        raise ValueError('此运行 ID 对应两个不同记录，请用 --kind 分别确认。')
    if any(row[k].get('repeat_spec', spec) != spec for k, row in records.items()):
        raise ValueError('记录已标为不同规格，拒绝覆盖。')
    assign(root, rid, records, spec)
    return list(records)


def _records(root, rid, detail=False, history=None):
    quality, tool = (_artifact(root, kind, rid, detail) or _published(root, history, kind, rid, detail)
                     for kind in TRACKS)
    if _pair(quality, tool):
        return [dict(quality, key=f'q:{rid}', tool=tool['tool'])]
    return [dict(row, key=f'{prefix}:{rid}') for prefix, row in (('q', quality), ('t', tool)) if row]


def archive(root: Path, limit=100, *, history: Path | None = None):
    candidates = {}
    for kind, files in (('quality', ('manifest.json',)), ('tool', ('summary.json', 'manifest.json'))):
        bucket = _bucket(root, kind)
        if not bucket.is_dir() or bucket.is_symlink():
            continue
        for folder in bucket.iterdir():
            if not safe_id(folder.name) or folder.is_symlink() or not folder.is_dir():
                continue
            try:
                times = [(folder / name).stat().st_mtime for name in files if (folder / name).is_file()]
            except OSError:
                continue  # The archive can change while a run is being published.
            if times:
                candidates[folder.name] = max(*times, candidates.get(folder.name, 0))
    if history is not None:
        for kind in TRACKS:
            for path in (history / kind).glob('*.json'):
                if safe_id(path.stem) and path.is_file():
                    candidates.setdefault(path.stem, 0)
    rows = []
    for rid in sorted(candidates, key=lambda rid: (candidates[rid], rid), reverse=True):
        rows.extend(_records(root, rid, history=history))
        if limit is not None and len(rows) >= limit:
            break
    return rows[:limit]


def compare(root: Path, keys, *, history: Path | None = None):
    if not 1 <= len(keys) <= MAX_COMPARE or len(set(keys)) != len(keys):
        raise ValueError(f'请选择 1–{MAX_COMPARE} 条不同的评测记录。')
    for key in keys:
        prefix, sep, rid = key.partition(':')
        if not sep or prefix not in ('q', 't') or not safe_id(rid):
            raise ValueError('评测记录 ID 无效。')
    by_id = {rid: _records(root, rid, detail=True, history=history) for rid in {key[2:] for key in keys}}
    indexed = {row['key']: row for rows in by_id.values() for row in rows}
    # A tool-only URL should still work if a matching quality report arrives later.
    for rows in by_id.values():
        if len(rows) == 1 and 'quality' in rows[0] and 'tool' in rows[0]:
            row = rows[0]
            indexed[f"t:{row['run_id']}"] = row
    return {'runs': [dict(indexed[key], key=key) for key in keys if key in indexed],
            'missing': [key for key in keys if key not in indexed]}
