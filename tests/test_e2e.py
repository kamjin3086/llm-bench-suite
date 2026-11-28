import unittest,sys,os,json,tempfile,shutil,threading,uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from benchcore.base import ROOT,read_config,load_json
from benchcore.runner import run,latest

class MockHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.endswith('/models'):
            body={'data':[{'id':'mock-qwen'}]};self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(body).encode())
        else:self.send_response(404);self.end_headers()
    def do_POST(self):
        req=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        text=req['messages'][-1]['content']
        if 'mutable' in text:answer='{"choice":"B"}'
        elif '429' in text:answer='{"status":"rate_limited","retry_after":7}'
        elif '最终一致性' in text:answer='最终一致性允许短时间读到旧值，不过副本经过同步会收敛；不像强一致性每次读都保证最新。'
        else:answer='{"choice":"B"}'
        body={'choices':[{'message':{'content':answer},'finish_reason':'stop'}],'usage':{'prompt_tokens':30,'completion_tokens':20}}
        self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(body,ensure_ascii=False).encode())
    def log_message(self,*args):pass

FAKE_PI='''#!/usr/bin/env python3
import sys,json,pathlib
args=sys.argv[1:]
if '--mode' in args and 'json' in args:
 p=pathlib.Path('app.py')
 s=p.read_text().replace('start=i # BUG: must skip cursor','start=i+1 # fixed')
 p.write_text(s)
 print(json.dumps({'type':'tool_execution_start','toolName':'edit'}))
 print(json.dumps({'type':'message_end','message':{'role':'assistant','content':[{'type':'text','text':'Fixed pagination cursor and reran tests'}],'usage':{'input':100,'output':30}}}))
 print(json.dumps({'type':'agent_settled','aborted':False}))
else:
 prompt=args[-1]
 obj=json.loads(prompt.split('INPUT_JSON:')[-1].strip())
 out={'schema':'llm-bench.judge-result.v1','batch_id':obj['batch_id'],'results':[{'id':c['id'],'scores':{x['id']:2 for x in c['criteria']},'flags':[],'reason':'Adequate quality.'} for c in obj['cases']]}
 print(json.dumps(out))
'''

class EndToEnd(unittest.TestCase):
    def test_direct_agent_judge_report(self):
        server=HTTPServer(('127.0.0.1',0),MockHandler);worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        run_id='test-'+uuid.uuid4().hex[:12]
        cfg=read_config()
        cfg['model'].update(base_url=f'http://127.0.0.1:{server.server_port}/v1',id='mock-qwen',label='mock end-to-end')
        cfg['judge'].update(enabled=True,provider='mockcloud',model='mockjudge')
        cfg['agent']['enabled']=True
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'pi';file.write_text(FAKE_PI);file.chmod(0o755)
            env=os.environ.copy();env['PATH']=tmp+os.pathsep+env.get('PATH','')
            try:
                with patch.dict(os.environ,env),patch('benchcore.runner.read_config',return_value=cfg):
                    target=run(suite='standard',only='CODE-018,INSTRUCT-001,CHAT-001,AGENT-001',run_id=run_id)
                data=load_json(target/'results.json')
                self.assertIsNone(data['summary']['overall']) # partial suite must never have comparable overall
                self.assertEqual(data['summary']['scored'],4)
                for name in ('CODE-018','INSTRUCT-001','AGENT-001'):
                    item=load_json(target/'responses'/(name+'.json'))
                    self.assertEqual(item['score'],100,(name,item))
                c=load_json(target/'responses/CHAT-001.json')
                self.assertEqual(c['status'],'scored');self.assertEqual(c['judge']['score'],66.67)
                report=(target/'report.html').read_text()
                self.assertIn('模型质量评测报告',report)
                self.assertIn('Mock' if 'Mock' in report else 'mock end-to-end',report)
                self.assertTrue(list((target/'judge').glob('*.output.json')))
            finally:shutil.rmtree(ROOT/'results'/run_id,ignore_errors=True)
        server.shutdown();server.server_close();worker.join(timeout=2)
if __name__=='__main__':unittest.main()
