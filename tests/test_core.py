import unittest,sys,os,json,tempfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from benchcore.base import cases,parse_json_text,same,ROOT
from benchcore.scoring import score_tests,score_agent
from collections import Counter
class SuiteTests(unittest.TestCase):
    def test_70_cases_and_distribution(self):
        c=cases();self.assertEqual(len(c),70)
        self.assertEqual(Counter(x['category'] for x in c),{'code':22,'agent':16,'reasoning':16,'instruction':5,'context':5,'chat':6})
        self.assertEqual(Counter(x['language'] for x in c),{'zh':49,'en':21})
        self.assertEqual(Counter(x['scope'] for x in c),{'general':49,'personal':21})
        self.assertEqual(Counter(x['difficulty'] for x in c),{'hard':32,'medium':32,'easy':6})
        self.assertEqual(sum(c['kind'] in ('judge','agent_judge') for c in cases()),17)
    def test_agent_fixtures_present(self):
        for i in range(1,17):
            key=f'A{i:02}'
            self.assertTrue((ROOT/'fixtures'/key/'README.md').is_file())
            self.assertTrue((ROOT/'hidden'/(key+'.json')).is_file())
    def test_json_numbers_bool_and_matching(self):
        self.assertFalse(same(False,0));self.assertTrue(same(0.15385,0.1538))
        self.assertEqual(parse_json_text('```json\n{"a":3}\n```'),{'a':3})
    def test_python_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'solver.py';p.write_text('def solve(d): return d["x"]+1')
            x=score_tests('python',p,[{'input':{'x':2},'expected':3},{'input':{'x':5},'expected':7}])
            self.assertEqual(x['score'],50)
    @unittest.skipUnless(shutil.which('node'),'Node.js unavailable')
    def test_javascript_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'solver.cjs';p.write_text('module.exports={solve:(d)=>d.a+1}')
            x=score_tests('js',p,[{'input':{'a':2},'expected':3}]);self.assertEqual(x['score'],100)
    def test_agent_working_copy_scoring(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Path(tmp)/'agent';shutil.copytree(ROOT/'fixtures'/'A01',w)
            case=next(c for c in cases() if c['id']=='AGENT-001')
            before=score_agent(case,w)
            self.assertLess(before['score'],100)
            p=w/'app.py';p.write_text(p.read_text().replace('start=i # BUG: must skip cursor','start=i+1 # fixed'))
            after=score_agent(case,w)
            self.assertEqual(after['score'],100)

if __name__=='__main__':unittest.main()

class StrictFormat(unittest.TestCase):
    def test_json_instruction_rejects_prose_or_fences(self):
        from benchcore.scoring import score_direct
        case=next(x for x in cases() if x['id']=='INSTRUCT-001')
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            self.assertEqual(score_direct(case,'Here: {"status":"rate_limited","retry_after":7}',d)['score'],0)
            self.assertEqual(score_direct(case,'{"status":"rate_limited","retry_after":7}',d)['score'],100)
