"""Deterministic answer grading and subprocess-isolated smoke-test execution."""
from __future__ import annotations
from functools import partial
from pathlib import Path
import json, os, sys, shutil, subprocess, time, re
from .base import ROOT,extract_code,parse_json_text,same,load_json

PY_RUNNER=r'''
import sys,json,importlib.util
file=sys.argv[1]
from pathlib import Path
sys.path.insert(0,str(Path(file).resolve().parent))
spec=importlib.util.spec_from_file_location('evaluated_app',file)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
for line in sys.stdin:
  try:
    arg=json.loads(line)
    result=m.solve(arg)
    print(json.dumps({'ok':True,'value':result},ensure_ascii=False,allow_nan=False),flush=True)
  except Exception as e: print(json.dumps({'ok':False,'error':f'{type(e).__name__}: {e}'}),flush=True)
'''
JS_RUNNER=r'''
const fs=require('fs'),readline=require('readline');
let mod=require(process.argv[1]);
if(typeof mod.solve!=='function')throw new Error('module.exports.solve must be function');
const rl=readline.createInterface({input:process.stdin});
rl.on('line',line=>{try {const ret=mod.solve(JSON.parse(line));if(ret&&typeof ret.then==='function')throw new Error('async solve unsupported'); console.log(JSON.stringify({ok:true,value:ret===undefined?null:ret}));}catch(e){console.log(JSON.stringify({ok:false,error:String(e)}));}});
'''

# V8 reserves a large virtual address range for its pointer cage at startup, so the
# Python address-space cap aborts node before any user code runs. Give node room and
# bound its memory with the V8 heap limit instead; V8 then aborts cleanly on overflow.
PY_MEM_MB=768
NODE_MEM_MB=4096
NODE_HEAP_MB=512

def limits(mem_mb):
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU,(12,13))
        resource.setrlimit(resource.RLIMIT_AS,(mem_mb*1024*1024,mem_mb*1024*1024))
        resource.setrlimit(resource.RLIMIT_FSIZE,(8*1024*1024,8*1024*1024))
    except Exception:pass

def score_tests(language,sourcefile,tests,timeout=18):
    runner=PY_RUNNER if language=='python' else JS_RUNNER
    exe=sys.executable if language=='python' else shutil.which('node')
    if not exe:return {'score':None,'error':'Node.js is required for JS test cases','checks':[],'kind':'environment_error'}
    if language=='python':cmd=[exe,'-I','-c',runner,str(sourcefile.resolve())]
    else:cmd=[exe,f'--max-old-space-size={NODE_HEAP_MB}','-e',runner,str(sourcefile.resolve())]
    mem_mb=PY_MEM_MB if language=='python' else NODE_MEM_MB
    inputs=''.join(json.dumps(t['input'],ensure_ascii=False)+'\n' for t in tests)
    try:
        p=subprocess.run(cmd,input=inputs,text=True,capture_output=True,timeout=timeout,cwd=sourcefile.parent,preexec_fn=partial(limits,mem_mb) if os.name=='posix' else None)
        lines=p.stdout.splitlines();got=[]
        for line in lines:
            try:got.append(json.loads(line))
            except:pass
        checks=[]
        for i,t in enumerate(tests):
            result=got[i] if i<len(got) else {'ok':False,'error':'missing output'}
            passed=result.get('ok',False) and same(result.get('value'),t['expected'])
            checks.append({'passed':passed,'expected':t['expected'],'actual':result.get('value'), 'error':result.get('error','')})
        return {'score':round(100*sum(x['passed'] for x in checks)/len(checks),2),'checks':checks,'error':p.stderr[-1200:] if p.returncode else None,'kind':'tests'}
    except subprocess.TimeoutExpired:
        return {'score':0,'checks':[],'error':'test execution timed out','kind':'tests'}
    except Exception as ex:return {'score':0,'checks':[],'error':str(ex),'kind':'tests'}

def score_direct(case,text,run_dir):
    kind=case['kind'];id=case['id']
    if kind=='json_answer':
        try:
            value=json.loads(text.strip())  # exact JSON-only contract; prose/fences are failures
            passed=same(value,case['expected'])
            return {'score':100 if passed else 0,'checks':[{'passed':passed,'actual':value,'expected':case['expected']}],'kind':'exact_json'}
        except Exception as exc:return {'score':0,'kind':'exact_json','error':str(exc),'checks':[]}
    if kind in ('python_fn','js_fn'):
        language='python' if kind=='python_fn' else 'js'
        out=run_dir/'generated';out.mkdir(exist_ok=True)
        path=out/(id+('.py' if language=='python' else '.cjs'))
        path.write_text(extract_code(text,language),encoding='utf-8')
        return score_tests(language,path,case['tests'])
    if kind=='judge':return {'score':None,'kind':'judge','pending':True}
    raise ValueError('unsupported direct type '+kind)

def score_agent(case,workspace):
    oid=case['fixture'];oracle=load_json(ROOT/'hidden'/f'{oid}.json')
    file=workspace/'app.py'
    if not file.exists():return {'score':0,'error':'app.py deleted','checks':[],'kind':'agent_tests'}
    result=score_tests('python',file,oracle['tests'])
    if result['score'] is None:return result
    extra=oracle['extra'];penalties=[]
    for name in extra.get('required_files',[]):
        if not (workspace/name).is_file():penalties.append('missing '+name)
    if extra.get('minimum_public_tests'):
        text=(workspace/'test_public.py').read_text(encoding='utf-8') if (workspace/'test_public.py').exists() else ''
        count=len(re.findall(r'\bdef test_\w+',text))
        if count<extra['minimum_public_tests']:penalties.append('not enough regression tests')
    result['functional_score']=result['score']
    result['score']=round(max(0,result['score']-15*len(penalties)),2)
    result['penalties']=penalties
    result['kind']='agent_tests'
    return result
