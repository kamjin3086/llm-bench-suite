"""Explicit, immutable run-to-spec assignments and per-track repeat statistics."""
from statistics import mean

from .base import load_json, safe_id, save_json

SPEC_FIELDS = ('id', 'label', 'model_id', 'weights', 'draft', 'backend', 'template', 'sampling', 'environment')


def validate_spec(spec):
    fields = set(SPEC_FIELDS)
    if not isinstance(spec, dict) or not fields <= spec.keys() or spec.keys() - fields - {'model_aliases'}:
        raise ValueError('规格 JSON 必须包含：' + ', '.join(SPEC_FIELDS) + '；可选 model_aliases。')
    if any(not isinstance(spec[k], str) or not spec[k].strip() or len(spec[k]) > 500 for k in SPEC_FIELDS):
        raise ValueError('规格字段须为非空字符串，最多 500 字符。')
    aliases = spec.get('model_aliases', [])
    if not isinstance(aliases, list) or len(aliases) > 20 or any(
        not isinstance(alias, str) or not alias.strip() or len(alias) > 500 for alias in aliases
    ):
        raise ValueError('model_aliases 须为至多 20 个非空 API 模型 ID。')
    spec = {k: spec[k].strip() for k in SPEC_FIELDS}
    if not safe_id(spec['id']):
        raise ValueError('规格 ID 无效。')
    alternate = sorted({alias.strip() for alias in aliases} - {spec['model_id']})
    if alternate:
        spec['model_aliases'] = alternate
    return spec


def matches_model(spec, model_id):
    return bool(spec and (spec['model_id'] == model_id or model_id in spec.get('model_aliases', ())))


def assignment_path(root, kind, run_id):
    return root / '.repeat-specs' / kind / f'{run_id}.json'


def assignment(root, kind, run_id, model_id):
    path = assignment_path(root, kind, run_id)
    try:
        spec = validate_spec(load_json(path)) if not path.is_symlink() else None
    except (OSError, ValueError):
        return None
    return spec if matches_model(spec, model_id) else None


def assign(root, run_id, kinds, spec):
    spec = validate_spec(spec)
    if not safe_id(run_id) or not kinds or any(kind not in ('quality', 'tool') for kind in kinds):
        raise ValueError('运行 ID 或评测类型无效。')
    paths = [assignment_path(root, kind, run_id) for kind in kinds]
    for path in paths:
        if path.is_symlink() or (path.exists() and load_json(path) != spec):
            raise ValueError(f'已有不同规格标记，拒绝覆盖：{path}')
    for path in paths:
        if not path.exists():
            save_json(path, spec)


def repeat_summary(rows):
    groups, unassigned = {}, []
    for row in rows:
        for kind in ('quality', 'tool'):
            if kind not in row:
                continue
            track = row[kind]
            spec = track.get('repeat_spec')
            run = {k: row.get(k) for k in ('key', 'run_id', 'started_at', 'label', 'model_id')}
            run.update({k: track.get(k) for k in ('status', 'score', 'suite', 'report')})
            if not spec:
                unassigned.append(dict(run, track=kind))
                continue
            # Reusing an ID with different specification fields must never silently pool scores.
            key = (*[spec[field] for field in SPEC_FIELDS], tuple(spec.get('model_aliases', ())))
            group = groups.setdefault(key, {'spec': spec, 'quality': {}, 'tool': {}, 'excluded': []})
            protocol = track.get('repeat_protocol')
            if track.get('status') != 'finished' or track.get('score') is None:
                group['excluded'].append(dict(run, track=kind, reason='incomplete'))
            elif not protocol:
                group['excluded'].append(dict(run, track=kind, reason='unknown_protocol'))
            else:
                cohort = group[kind].setdefault(protocol, {'protocol': protocol, 'suite': run['suite'], 'runs': []})
                cohort['runs'].append(run)
    for group in groups.values():
        for kind in ('quality', 'tool'):
            cohorts = list(group[kind].values())
            for cohort in cohorts:
                scores = [run['score'] for run in cohort['runs']]
                n = len(scores)
                cohort.update(n=n, mean=round(mean(scores), 2) if n > 1 else None,
                              min=min(scores), max=max(scores))
            group[kind] = cohorts
    return {'groups': list(groups.values()), 'unassigned': unassigned}
