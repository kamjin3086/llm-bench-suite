import json
import tempfile
import unittest
from pathlib import Path

from benchcore.archive import archive, mark_repeat, publish
from benchcore.repeats import repeat_summary

SPEC = dict(id='variant-a', label='Variant A', model_id='same-api-id', weights='v2',
            draft='ht4', backend='engine 1', template='sharp hash',
            sampling='0.7 / 0.9 / 20', environment='CPU/GPU + container image')


class RepeatTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / 'results'
        self.history = self.base / 'history'

    def put(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding='utf-8')

    def quality(self, rid, score, *, temp=0.7, judge='pi/model', state='finished'):
        folder = self.root / rid
        manifest = dict(run_id=rid, label='Same display name', model_id=SPEC['model_id'],
                        status=state, suite='standard', suite_sha256='q1',
                        case_ids=[f'C-{i:02d}' for i in range(70)],
                        config={'generation': {'temperature': temp}, 'agent': {'enabled': True}})
        self.put(folder / 'manifest.json', manifest)
        self.put(folder / 'results.json', dict(manifest, summary=dict(overall=score, total=70,
                 errors=0, pending=0 if score is not None else 17, scored=70 if score is not None else 53)))
        if judge:
            self.put(folder / 'judge/session-batch-001.metadata.json', {'model_label': judge})

    def tool(self, rid, score, *, version='3.1.0'):
        folder = self.root / 'tool-eval-bench' / rid
        manifest = dict(run_id=rid, model_label='Same display name', model_id=SPEC['model_id'],
                        status='finished', suite='standard', trials=1, no_think_override=False,
                        generation={'temperature': 0.7})
        self.put(folder / 'manifest.json', manifest)
        self.put(folder / 'summary.json', dict(manifest, final_score=score, total_scenarios=2,
                                               tool_eval_bench_version=version))
        self.put(folder / 'result.json', {'config': {'scenario_ids': ['TC-1', 'TC-2'],
                 'alpha': 0.3, 'weight_by_difficulty': False, 'backend': 'halogen'}})

    def stats(self):
        return repeat_summary(archive(self.root, limit=None, history=self.history))

    def mark(self, rid, spec=SPEC):
        return mark_repeat(self.root, self.history, rid, spec)

    def test_means_are_independent_and_exclude_pending(self):
        self.quality('round-a', 80)
        self.quality('round-b', 90)
        self.quality('pending', None, state='awaiting_judge')
        self.quality('unmarked', 100)
        for rid, value in [('round-a', 85), ('round-b', 95), ('pending', 99)]:
            self.tool(rid, value)
            self.mark(rid)
        stats = self.stats()
        group, = stats['groups']
        q, = group['quality']
        t, = group['tool']
        self.assertEqual([q[k] for k in ('n', 'mean', 'min', 'max')], [2, 85, 80, 90])
        self.assertEqual([t[k] for k in ('n', 'mean', 'min', 'max')], [3, 93, 85, 99])
        self.assertEqual(group['excluded'][0]['reason'], 'incomplete')
        self.assertEqual(stats['unassigned'][0]['run_id'], 'unmarked')

    def test_different_specs_sampling_judges_and_tool_versions_stay_separate(self):
        for rid, spec, temperature, judge, version in [
            ('base', SPEC, 0.7, 'pi/model', '3.1.0'),
            ('other-sampling', SPEC, 0.6, 'pi/model', '3.1.0'),
            ('other-judge', SPEC, 0.7, 'pi/another', '3.2.0'),
            ('other-draft', dict(SPEC, draft='different'), 0.7, 'pi/model', '3.1.0'),
        ]:
            self.quality(rid, 90, temp=temperature, judge=judge)
            self.tool(rid, 95, version=version)
            self.mark(rid, spec)
        groups = self.stats()['groups']
        self.assertEqual(len(groups), 2)
        base = next(g for g in groups if g['spec'] == SPEC)
        self.assertEqual(len(base['quality']), 3)
        self.assertTrue(all(q['mean'] is None for q in base['quality']))
        self.assertEqual(sorted(t['n'] for t in base['tool']), [1, 2])

    def test_only_explicit_model_aliases_can_share_a_repeat_group(self):
        self.quality('primary', 80)
        self.quality('renamed', 90)
        path = self.root / 'renamed' / 'manifest.json'
        manifest = json.loads(path.read_text())
        self.put(path, dict(manifest, model_id='confirmed-alias'))
        with self.assertRaises(ValueError):
            self.mark('renamed')
        spec = dict(SPEC, model_aliases=['confirmed-alias'])
        self.mark('primary', spec)
        self.mark('renamed', spec)
        group, = self.stats()['groups']
        summary, = group['quality']
        self.assertEqual((summary['n'], summary['mean']), (2, 85))

    def test_missing_judge_and_unknown_scope_are_excluded(self):
        self.quality('missing', 90, judge=None)
        self.mark('missing')
        group, = self.stats()['groups']
        self.assertEqual(group['excluded'][0]['reason'], 'unknown_protocol')
        self.assertFalse(group['quality'])

    def test_archive_retains_mark_and_rejects_overwrites(self):
        self.quality('old', 88)
        with self.assertRaises(ValueError):
            self.mark('old', dict(SPEC, model_id='wrong'))
        self.mark('old')
        publish(self.root, self.history, 'old')
        (self.root / 'old' / 'manifest.json').unlink()
        (self.root / '.repeat-specs/quality/old.json').unlink()
        self.assertEqual(self.stats()['groups'][0]['quality'][0]['min'], 88)
        with self.assertRaises(ValueError):
            self.mark('old', dict(SPEC, draft='wrong'))
