import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1]/'scripts'/'bench_operator.py'
spec = importlib.util.spec_from_file_location('bench_operator', SCRIPT)
operator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(operator)


class OperatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.patchers = [patch.object(operator,'ROOT',root),
                         patch.object(operator,'CONFIG',root/'config.json'),
                         patch.object(operator,'RESULTS',root/'results'),
                         patch.object(operator,'JOBS',root/'results/.bench-jobs')]
        for p in self.patchers:
            p.start();self.addCleanup(p.stop)
        self.cfg = {'model':{'base_url':'http://127.0.0.1:8731/v1','id':'auto','api_key':'secret-token','label':'Demo'},
                'generation':{'reasoning_effort':'medium','temperature':0.0,'max_completion_tokens':8192},
                'agent':{'enabled':True,'provider':'llm-bench-local'},
                'judge':{'enabled':False,'provider':'','model':'','thinking':'medium'}}
        operator.dump(operator.CONFIG,self.cfg)

    def args(self,**kwargs):
        a={k:None for k in ('base_url','model_id','label','reasoning_effort','temperature','max_tokens','judge_provider','judge_model','judge_thinking','judge_enabled','agent_enabled')}
        a.update(dry_run=False)
        a.update(kwargs)
        return SimpleNamespace(**a)

    def test_inspect_redacts_secret(self):
        data=operator.inspect()
        self.assertNotIn('secret-token',json.dumps(data))
        self.assertEqual(data['model']['id'],'auto')
        self.assertEqual(data['recent_quality'],[])

    def test_configure_dry_run_and_write_backup(self):
        data=operator.configure(self.args(model_id='qwen-local',judge_provider='provider',judge_model='strong',judge_enabled=True,dry_run=True))
        self.assertFalse(data['changed'])
        self.assertEqual(operator.load(operator.CONFIG)['model']['id'],'auto')
        data=operator.configure(self.args(model_id='qwen-local',judge_provider='provider',judge_model='strong',judge_enabled=True))
        self.assertTrue(data['changed'])
        self.assertEqual(operator.load(operator.CONFIG)['model']['id'],'qwen-local')
        self.assertTrue((operator.ROOT/data['backup']).exists())
        self.assertEqual(operator.load(operator.ROOT/data['backup'])['model']['id'],'auto')

    def test_reject_incomplete_judge_and_invalid_url(self):
        with self.assertRaises(ValueError):operator.configure(self.args(judge_enabled=True))
        with self.assertRaises(ValueError):operator.configure(self.args(base_url='file:///etc/passwd'))
        self.assertEqual(operator.load(operator.CONFIG),self.cfg)

    def test_quality_summary_compact(self):
        folder=operator.RESULTS/'run-123'
        operator.dump(folder/'manifest.json',{'case_ids':['CODE-001','CHAT-001','AGENT-001'],'status':'awaiting_judge','model_id':'x','suite':'smoke'})
        operator.dump(folder/'results.json',{'summary':{'overall':None,'scored':1,'pending':2,'errors':1,'categories':{'code':{'score':87,'scored':1,'total':1}}}})
        operator.dump(folder/'responses/CODE-001.json',{'status':'scored','score':87})
        operator.dump(folder/'responses/CHAT-001.json',{'status':'pending_judge'})
        operator.dump(folder/'responses/AGENT-001.json',{'status':'error','error':'pi not found'})
        s=operator.summarize('run-123')
        self.assertIsNone(s['overall'])
        self.assertEqual(s['scored'],1)
        self.assertEqual(s['attention_cases'][0]['id'],'AGENT-001')
        self.assertEqual(s['attention_cases'][1]['id'],'CHAT-001')
        self.assertNotIn('responses',s)

    def test_worker_success_and_failure(self):
        for name,code,status in [('ok',0,'finished'),('bad',4,'failed')]:
            jid='quality-'+name
            job={'job_id':jid,'kind':'quality','status':'queued',
                 'run_id':name,'command':[sys.executable,'-c',f'import sys;sys.exit({code})']}
            operator.dump(operator.JOBS/(jid+'.json'),job)
            rc=operator.worker(jid)
            self.assertEqual(rc,0 if code==0 else 1)
            state=operator.job_status(jid)
            self.assertEqual(state['status'],status)
            self.assertEqual(state['exit_code'],code)
            self.assertEqual(operator.wait_for(jid,0)['status'],status)

    def test_session_mode_avoids_spawning_cloud_judge(self):
        cmd = operator.commands_for('quality','standard','example-run',None,'session')
        self.assertEqual(cmd[-1], '--skip-judge')
        cloud = operator.commands_for('quality','standard','example-run',None,'configured')
        self.assertNotIn('--skip-judge',cloud)
        tool = operator.commands_for('tool','standard','example-run',None,'session')
        self.assertNotIn('--skip-judge',tool)

    def test_project_skill_exists_and_matches_visible_copy(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual((root/'skills/benchmark/SKILL.md').read_bytes(),
                         (root/'.pi/skills/benchmark/SKILL.md').read_bytes())
        self.assertIn('benchmark', (root/'AGENTS.md').read_text())

if __name__=='__main__':unittest.main()
