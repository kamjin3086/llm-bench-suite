"""Test current Pi session grading without invoking a cloud judge."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('session_judge', ROOT/'scripts/session_judge.py')
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class SessionJudgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run = self.root/'results'/'run1'
        (self.run/'responses').mkdir(parents=True)
        self.case = {'id':'CHAT-001', 'kind':'judge',
                     'rubric':[{'id':'accuracy'}, {'id':'clarity'}]}
        bridge.save_json(self.run/'manifest.json',
                         {'run_id':'run1','case_ids':['CHAT-001'],'status':'awaiting_judge'})
        bridge.save_json(self.run/'responses'/'CHAT-001.json',
                         {'id':'CHAT-001','status':'pending_judge','response':{'text':'Answer'}})
        row = {'id':'CHAT-001','prompt':'Question','answer':'Answer',
               'reference':'Checklist','criteria':self.case['rubric']}
        for p in [
            patch.object(bridge,'ROOT',self.root),
            patch.object(bridge,'run_dir_for',lambda x:self.run if x=='run1' else self.root/'missing'),
            patch.object(bridge,'read_config',
                         lambda:{'judge':{'max_batch_chars':11000,'max_cases_per_batch':4}}),
            patch.object(bridge,'judge_batches',lambda cfg,folder:[[row]]),
            patch.object(bridge,'find_case',lambda cid:self.case),
            patch.object(bridge,'build_report',lambda folder:folder/'report.html')
        ]:
            p.start()
            self.addCleanup(p.stop)

    def verdict(self, score=3, flags=None):
        return {'schema':'llm-bench.judge-result.v1','batch_id':'batch-001',
                'results':[{'id':'CHAT-001','scores':{'accuracy':score,'clarity':3},
                            'flags':flags or [],'reason':'brief evidence'}]}

    def submit(self, verdict):
        source = self.root/'verdict.json'
        bridge.save_json(source,verdict)
        return bridge.submit('run1','batch-001',source,'gpt-6.2-sol')

    def test_prepare_show_submit_and_retry(self):
        plan = bridge.prepare('run1')
        self.assertEqual(plan['pending_batches'],1)
        self.assertEqual(bridge.show('run1','batch-001')['cases'][0]['id'],'CHAT-001')
        self.assertEqual(self.submit(self.verdict(2))['remaining'],0)
        scored = bridge.load_json(self.run/'responses'/'CHAT-001.json')
        self.assertEqual(scored['score'],83.33)
        self.assertEqual(scored['judge']['model'],'pi-session/gpt-6.2-sol')
        self.assertEqual(scored['status'],'scored')
        self.assertEqual(bridge.load_json(self.run/'manifest.json')['status'],'finished')
        self.assertEqual(self.submit(self.verdict(2))['status'],'already_submitted')
        with self.assertRaises(ValueError):
            self.submit(self.verdict(3))

    def test_invalid_verdict_rejected_before_score_changes(self):
        bridge.prepare('run1')
        invalid = self.verdict()
        del invalid['results'][0]['scores']['accuracy']
        with self.assertRaises(ValueError):
            self.submit(invalid)
        self.assertEqual(bridge.load_json(self.run/'responses'/'CHAT-001.json')['status'],
                         'pending_judge')

    def test_missing_context_remains_unscored(self):
        bridge.prepare('run1')
        self.submit(self.verdict(flags=['missing_context']))
        scored = bridge.load_json(self.run/'responses'/'CHAT-001.json')
        self.assertEqual(scored['status'],'needs_review')
        self.assertIsNone(scored['score'])

    def test_recover_partial_submission(self):
        bridge.prepare('run1')
        bridge.save_json(self.run/'judge'/'session-batch-001.output.json',self.verdict())
        self.assertEqual(self.submit(self.verdict())['status'],'already_submitted')
        self.assertEqual(bridge.load_json(self.run/'responses'/'CHAT-001.json')['status'],
                         'scored')

    def test_modified_input_detected(self):
        bridge.prepare('run1')
        f = self.run/'judge'/'session-batch-001.input.json'
        payload = bridge.load_json(f)
        payload['cases'][0]['prompt'] = 'TAMPERED'
        bridge.save_json(f,payload)
        with self.assertRaises(ValueError):
            bridge.show('run1','batch-001')


if __name__=='__main__':
    unittest.main()
