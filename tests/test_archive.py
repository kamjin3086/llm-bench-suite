import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchcore.archive import archive, compare, publish


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, folder, name, value):
        dest = self.root / folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(value), encoding='utf-8')

    def quality(self, rid, *, model='model', label='experiment', status='finished', score=0, ids=None):
        meta = {'model_id': model, 'label': label, 'status': status, 'suite': 'standard',
                'case_ids': ids or ['C-01', 'C-02'], 'suite_sha256': 'suite-hash',
                'config': {'private': 'never exposed'}}
        self.write(rid, 'manifest.json', meta)
        summary = {'overall': score, 'scored': 2, 'total': 2, 'pending': 0, 'errors': 0,
                   'categories': {'code': {'score': 0, 'scored': 2, 'total': 2}}}
        self.write(rid, 'results.json', dict(meta, summary=summary))
        self.write(rid, 'responses/C-01.json', {'response': 'never exposed'})

    def tool(self, rid, *, model='model', label='experiment', score=97, ids=None, version='3.1.0'):
        folder = f'tool-eval-bench/{rid}'
        meta = {'model_id': model, 'model_label': label, 'status': 'finished', 'suite': 'standard'}
        self.write(folder, 'manifest.json', dict(meta, trials=1))
        self.write(folder, 'summary.json', dict(meta, final_score=score, total_scenarios=2,
                                               safety_warnings=[{'evidence': 'never exposed'}], tool_eval_bench_version=version))
        self.write(folder, 'result.json', {'scores': {'category_scores': [
            {'category': 'A', 'label': 'Tool Selection', 'percent': 50, 'pass_count': 1,
             'partial_count': 0, 'fail_count': 1}], 'scenario_results': [{'raw_log': 'never exposed'}]},
            'config': {'scenario_ids': ids or ['TC-01', 'TC-02'], 'alpha': .7, 'weight_by_difficulty': False}})

    def test_archive_pairs_only_matching_experiment_identity(self):
        self.quality('paired')
        self.tool('paired')
        self.quality('different', label='first')
        self.tool('different', label='second')
        self.quality('quality-only')
        self.tool('tool-only')
        rows = {row['key']: row for row in archive(self.root)}
        self.assertEqual(set(rows), {'q:paired', 'q:different', 't:different', 'q:quality-only', 't:tool-only'})
        self.assertEqual(rows['q:paired']['quality']['score'], 0)
        self.assertEqual(rows['q:paired']['tool']['score'], 97)
        self.assertNotIn('categories', rows['q:paired']['tool'])
        self.assertNotIn('tool', rows['q:different'])
        self.assertNotIn('quality', rows['t:different'])

    def test_compare_preserves_order_and_projects_only_safe_fields(self):
        self.quality('pending', status='awaiting_judge', score=None)
        self.tool('standalone')
        result = compare(self.root, ['t:standalone', 'q:missing', 'q:pending'])
        self.assertEqual([r['key'] for r in result['runs']], ['t:standalone', 'q:pending'])
        self.assertEqual(result['missing'], ['q:missing'])
        tool, quality = [r[kind] for r, kind in zip(result['runs'], ('tool', 'quality'))]
        self.assertEqual(tool['warning_count'], 1)
        self.assertEqual(tool['categories'][0]['failed'], 1)
        self.assertIsNone(quality['score'])
        self.assertEqual(quality['categories'][0]['score'], 0)
        self.assertNotIn('never exposed', json.dumps(result))

    def test_scope_tracks_case_sets_and_upstream_version(self):
        for rid, case_ids, version in [('first', ['C-01', 'C-02'], '3.1.0'),
                                       ('same', ['C-02', 'C-01'], '3.1.0'),
                                       ('other', ['C-01', 'C-03'], '3.2.0')]:
            self.quality(rid, ids=case_ids)
            self.tool(rid, version=version)
        first, same, other = compare(self.root, ['q:first', 'q:same', 'q:other'])['runs']
        for kind in ('quality', 'tool'):
            self.assertIsNotNone(first[kind]['scope'])
            self.assertEqual(first[kind]['scope'], same[kind]['scope'])
            self.assertNotEqual(first[kind]['scope'], other[kind]['scope'])

    def test_active_and_corrupt_artifacts_do_not_break_other_records(self):
        self.quality('good')
        self.quality('active', status='running', score=50)
        # Simulate a prior snapshot while a resumed run is active.
        (self.root / 'active/results.json').write_text('{"status":"finished","summary":{"overall":50}}')
        self.write('tool-eval-bench/active', 'manifest.json', {'status': 'running'})
        self.write('tool-eval-bench/active', 'summary.json', {})
        (self.root / 'tool-eval-bench/active/summary.json').write_text('{')
        rows = {row['key']: row for row in archive(self.root)}
        self.assertEqual(rows['q:good']['quality']['score'], 0)
        self.assertIsNone(rows['q:active']['quality']['score'])
        self.assertEqual(rows['t:active']['tool']['status'], 'running')
        self.assertIsNone(rows['t:active']['tool']['score'])

    def test_rejects_invalid_duplicate_and_excessive_keys(self):
        for keys in ([], ['q:../outside'], ['x:good'], ['q:good', 'q:good'], [f'q:run-{i}' for i in range(7)]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                compare(self.root, keys)

    def test_publish_safe_final_tracks_and_read_from_a_fresh_checkout(self):
        self.quality('paired')
        self.tool('paired')
        (self.root / 'paired/report.html').write_text('never exposed')
        self.quality('pending', status='awaiting_judge', score=None)
        history = self.root / 'benchmark-history'
        paths = publish(self.root, history, 'paired')
        self.assertEqual(len(paths), 2)
        self.assertEqual(publish(self.root, history, 'pending'), [])
        for path in paths:
            text = path.read_text()
            self.assertNotIn('never exposed', text)
            self.assertNotIn('report', text)
        empty = self.root / 'no-local-results'
        rows = archive(empty, history=history)
        self.assertEqual([row['key'] for row in rows], ['q:paired'])
        self.assertNotIn('categories', rows[0]['quality'])
        self.assertEqual(rows[0]['tool']['score'], 97)
        detail = compare(empty, ['q:paired'], history=history)['runs'][0]
        self.assertIsNotNone(detail['quality']['scope'])
        self.assertEqual(detail['quality']['categories'][0]['score'], 0)
        self.assertEqual(detail['tool']['categories'][0]['passed'], 1)
        mixed = self.root / 'mixed-results'
        (mixed / 'paired').mkdir(parents=True)
        for name in ('manifest.json', 'results.json', 'report.html'):
            (mixed / 'paired' / name).write_bytes((self.root / 'paired' / name).read_bytes())
        self.assertEqual(len(archive(mixed, history=history)), 1)
        mixed_row = compare(mixed, ['q:paired'], history=history)['runs'][0]
        self.assertEqual(mixed_row['quality']['report'], '/report/paired')
        self.assertEqual(mixed_row['tool']['score'], 97)

    def test_tool_detail_link_survives_later_pairing(self):
        self.tool('later')
        self.assertEqual(archive(self.root)[0]['key'], 't:later')
        self.quality('later')
        self.assertEqual(archive(self.root)[0]['key'], 'q:later')
        self.assertEqual(compare(self.root, ['t:later'])['runs'][0]['tool']['score'], 97)
