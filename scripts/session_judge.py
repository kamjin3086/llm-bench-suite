#!/usr/bin/env python3
"""Current Pi session judge: validated, resumable import of blinded rubric batches.

Does not call a new model or API. Parent Pi reads one batch, scores it using
the current model, writes a JSON verdict and imports it with this script.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from benchcore.base import load_json, save_json, read_config
from benchcore.runner import judge_batches, validate_judge, find_case, run_dir_for, now
from benchcore.report import build_report

SCHEMA = 'llm-bench.session-judge-plan.v1'
ALLOWED_FLAGS = {'uncertain', 'insufficient_evidence', 'missing_context'}


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def run_directory(run_id):
    directory = run_dir_for(run_id)
    if not (directory / 'manifest.json').is_file():
        raise FileNotFoundError(f'Unknown quality run: {run_id}')
    return directory


def plan_path(directory):
    return directory / 'judge' / 'session-plan.json'


def get_plan(directory):
    path = plan_path(directory)
    if not path.exists():
        raise FileNotFoundError('No judge plan; first run prepare RUN_ID')
    plan = load_json(path)
    verify_plan(directory, plan)
    return plan


def verify_plan(directory, plan):
    if plan.get('schema') != SCHEMA or plan.get('run_id') != directory.name:
        raise ValueError('Judge plan schema/run mismatch')
    for entry in plan.get('batches', []):
        expected = f"session-{entry['batch_id']}.input.json"
        if entry.get('file') != expected:
            raise ValueError('Invalid batch filename')
        payload = load_json(directory / 'judge' / expected)
        if payload.get('schema') != 'llm-bench.judge.v1' or payload.get('batch_id') != entry['batch_id']:
            raise ValueError('Batch schema/id mismatch')
        if digest(payload) != entry['hash']:
            raise ValueError(f"Judge input changed since preparation: {entry['batch_id']}")
        if [x['id'] for x in payload['cases']] != entry['case_ids']:
            raise ValueError('Judge input case list mismatch')


def get_entry(plan, batch_id):
    entries = [x for x in plan['batches'] if x['batch_id'] == batch_id]
    if not entries:
        raise ValueError(f'Unknown batch: {batch_id}')
    return entries[0]


def status(run_id):
    directory = run_directory(run_id)
    plan = get_plan(directory)
    batches = []
    for entry in plan['batches']:
        output = directory / 'judge' / f"session-{entry['batch_id']}.output.json"
        batches.append({'batch_id': entry['batch_id'],
                        'status': 'submitted' if output.exists() else 'pending',
                        'cases': len(entry['case_ids']), 'case_ids': entry['case_ids'],
                        'input': str((directory / 'judge' / entry['file']).relative_to(ROOT))})
    return {'run_id': run_id, 'mode': 'current-pi-session',
            'total_batches': len(batches),
            'pending_batches': sum(x['status'] == 'pending' for x in batches),
            'batches': batches, 'report': str((directory / 'report.html').relative_to(ROOT))}


def prepare(run_id):
    directory = run_directory(run_id)
    manifest = load_json(directory / 'manifest.json')
    if manifest.get('status') == 'running':
        raise RuntimeError('Run is still executing; prepare batches after completion')
    path = plan_path(directory)
    if path.exists():
        return status(run_id)
    batches = judge_batches(read_config(), directory)
    jdir = directory / 'judge'
    jdir.mkdir(exist_ok=True)
    entries = []
    for i, batch in enumerate(batches, 1):
        bid = f'batch-{i:03d}'
        payload = {'schema': 'llm-bench.judge.v1', 'batch_id': bid, 'cases': batch}
        fname = f'session-{bid}.input.json'
        save_json(jdir / fname, payload)
        entries.append({'batch_id': bid, 'file': fname,
                        'hash': digest(payload), 'case_ids': [x['id'] for x in batch]})
    save_json(path, {'schema': SCHEMA, 'run_id': run_id,
                     'created_at': now(), 'source': 'current-pi-session', 'batches': entries})
    return status(run_id)


def show(run_id, batch_id):
    directory = run_directory(run_id)
    entry = get_entry(get_plan(directory), batch_id)
    if (directory / 'judge' / f'session-{batch_id}.output.json').exists():
        raise ValueError(f'Batch {batch_id} already scored')
    return load_json(directory / 'judge' / entry['file'])


def submit(run_id, batch_id, source, model_label):
    directory = run_directory(run_id)
    entry = get_entry(get_plan(directory), batch_id)
    input_payload = load_json(directory / 'judge' / entry['file'])
    verdict = load_json(source)
    validate_judge(verdict, input_payload)
    for x in verdict['results']:
        if set(x.get('flags', [])) - ALLOWED_FLAGS:
            raise ValueError('Unknown judge flag for ' + x['id'])
        if len(x.get('reason', '')) > 600:
            raise ValueError('Judge reason exceeds 600 characters: ' + x['id'])
    jdir = directory / 'judge'
    output = jdir / f'session-{batch_id}.output.json'
    existing = output.exists()
    if existing and load_json(output) != verdict:
        raise ValueError('Batch already scored with different results; refusing overwrite')
    updates = []
    for row in verdict['results']:
        cid = row['id']
        target = directory / 'responses' / (cid + '.json')
        result = load_json(target)
        if result.get('status') != 'pending_judge':
            previous = result.get('judge', {})
            if (existing and previous.get('source') == 'current-pi-session'
                    and previous.get('batch_id') == batch_id):
                continue
            raise RuntimeError(f'{cid} is not pending_judge; refusing to alter original score')
        item = find_case(cid)
        criterion_ids = [c['id'] for c in item['rubric']]
        values = row['scores']
        normalized = round(100 * sum(values[k] for k in criterion_ids)
                           / (3 * len(criterion_ids)), 2)
        result['judge'] = {'scores': values, 'score': normalized,
                           'flags': row.get('flags', []), 'reason': row.get('reason', ''),
                           'model': 'pi-session/' + model_label,
                           'source': 'current-pi-session', 'batch_id': batch_id}
        if {'insufficient_evidence', 'missing_context'} & set(row.get('flags', [])):
            result.update(status='needs_review', score=None)
        else:
            result['score'] = (round(float(result.get('auto_score') or 0) * .85
                                     + normalized * .15, 2)
                               if item['kind'] == 'agent_judge' else normalized)
            result['status'] = 'scored'
        updates.append((target, result))
    # Persist verdict before individual results so a failed import can be replayed.
    if not existing:
        save_json(output, verdict)
    for target, value in updates:
        save_json(target, value)
    save_json(jdir / f'session-{batch_id}.metadata.json',
              {'source': 'current-pi-session', 'model_label': model_label,
               'input_sha256': entry['hash'], 'submitted_at': now()})
    manifest = load_json(directory / 'manifest.json')
    states = [load_json(directory / 'responses' / (cid + '.json')).get('status')
              for cid in manifest['case_ids']
              if (directory / 'responses' / (cid + '.json')).exists()]
    manifest['status'] = ('awaiting_judge' if 'pending_judge' in states
                          else 'needs_review' if 'needs_review' in states else 'finished')
    manifest['updated_at'] = now()
    save_json(directory / 'manifest.json', manifest)
    build_report(directory)
    return {'run_id': run_id, 'batch_id': batch_id,
            'status': 'already_submitted' if existing else 'submitted',
            'scored_cases': len(updates), 'remaining': status(run_id)['pending_batches'],
            'report': str((directory / 'report.html').relative_to(ROOT))}


def main(argv=None):
    p = argparse.ArgumentParser(description='Current Pi session as rubric judge')
    sub = p.add_subparsers(dest='action', required=True)
    for name in ('prepare', 'status'):
        x = sub.add_parser(name)
        x.add_argument('run_id')
    x = sub.add_parser('show')
    x.add_argument('run_id')
    x.add_argument('batch_id')
    x = sub.add_parser('submit')
    x.add_argument('run_id')
    x.add_argument('batch_id')
    x.add_argument('--file', required=True)
    x.add_argument('--model-label', default='unidentified')
    a = p.parse_args(argv)
    try:
        if a.action == 'prepare':
            value = prepare(a.run_id)
        elif a.action == 'status':
            value = status(a.run_id)
        elif a.action == 'show':
            value = show(a.run_id, a.batch_id)
        else:
            value = submit(a.run_id, a.batch_id, a.file, a.model_label)
        print(json.dumps(value, ensure_ascii=False, indent=2))
        return 0
    except (RuntimeError, ValueError, KeyError, FileNotFoundError, OSError, TypeError) as e:
        print(json.dumps({'error': str(e), 'action': a.action}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
