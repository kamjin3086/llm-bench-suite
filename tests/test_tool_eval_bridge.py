"""Contract tests for the standalone bridge without an external install or a live model server."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ORIGINAL = Path(__file__).resolve().parent.parent / 'scripts' / 'tool_eval_bridge.py'

MOCK_TOOL = r'''#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
args=sys.argv[1:]
if '--json-file' in args:
    path=Path(args[args.index('--json-file')+1]); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({"schema_version":"1","tool_eval_bench_version":"3.1.mock", "run_id":"upstream-123","final_score":84,"total_scenarios":15,"rating":"GOOD","safety_warnings":[]}))
    Path('captured.json').write_text(json.dumps({"argv":args,"api_key":os.getenv("TOOL_EVAL_API_KEY"),"cwd":os.getcwd()}))
    print('{"event":"benchmark_complete","final_score":84}',file=sys.stderr)
else:
    print('ok')
'''

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'scripts').mkdir()
        (self.root / 'scripts' / 'tool_eval_bridge.py').write_bytes(ORIGINAL.read_bytes())
        self.script = self.root / 'scripts' / 'tool_eval_bridge.py'
        self.mock = self.root / 'fake-tool-eval-bench'
        self.mock.write_text(MOCK_TOOL)
        self.mock.chmod(0o755)
        cfg = {
            'model': {'base_url':'http://127.0.0.1:8731/v1','id':'Qwen3.8Flash','api_key':'secret-test-key','label':'Local model'},
            'generation': {'seed':42,'temperature':0,'timeout_seconds':300,'reasoning_effort':'medium'}
        }
        (self.root / 'config.json').write_text(json.dumps(cfg))

    def bridge(self, *arguments):
        return subprocess.run([sys.executable, str(self.script), *arguments, '--tool-bin',str(self.mock)],text=True,capture_output=True)

    def test_smoke_produces_separate_artifacts(self):
        p=self.bridge('run','--suite','smoke','--run-id','mock-1')
        self.assertEqual(p.returncode,0,p.stderr)
        d=self.root/'results'/'tool-eval-bench'/'mock-1'
        summary=json.loads((d/'summary.json').read_text())
        self.assertEqual(summary['final_score'],84)
        self.assertEqual(summary['status'],'finished')
        self.assertTrue((d/'result.json').is_file())
        capture=json.loads((d/'captured.json').read_text())
        argv=capture['argv']
        self.assertIn('--short',argv)
        self.assertIn('--backend',argv)
        self.assertEqual(argv[argv.index('--backend')+1],'halogen')
        self.assertEqual(argv[argv.index('--model')+1],'Qwen3.8Flash')
        self.assertEqual(json.loads(argv[argv.index('--backend-kwargs')+1]),{'reasoning_effort':'medium'})
        self.assertEqual(capture['api_key'],'secret-test-key')
        manifest=(d/'manifest.json').read_text()
        self.assertNotIn('secret-test-key',manifest)
        self.assertNotIn('secret-test-key',(d/'run.log').read_text())

    def test_no_think_and_suite_selection(self):
        p=self.bridge('run','--suite','zh','--no-think','--run-id','mock-zh')
        self.assertEqual(p.returncode,0,p.stderr)
        a=json.loads((self.root/'results'/'tool-eval-bench'/'mock-zh'/'captured.json').read_text())['argv']
        self.assertIn('--no-think',a)
        self.assertNotIn('--backend-kwargs',a)
        self.assertEqual(a[a.index('--locale')+1],'zh')

    def test_preview_is_read_only(self):
        p=self.bridge('run','--suite','hard','--run-id','just-preview','--preview')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn('--hardmode',p.stdout)
        self.assertFalse((self.root/'results').exists())

    def test_does_not_overwrite(self):
        p1=self.bridge('run','--run-id','test-id')
        p2=self.bridge('run','--run-id','test-id')
        self.assertEqual(p1.returncode,0,p1.stderr)
        self.assertNotEqual(p2.returncode,0)
        self.assertIn('exists',p2.stderr)

    def test_probe_command_uses_shared_config(self):
        p=self.bridge('probe','--check-tools')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn('--check-tools',p.stdout)
        self.assertIn('Qwen3.8Flash',p.stdout)

if __name__ == '__main__':unittest.main()
