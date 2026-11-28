"""Run Pi in isolated sessions; local Agent / cloud judge use different pinned providers."""
from __future__ import annotations
from pathlib import Path
import shutil,os,sys,json,subprocess,time,datetime
from .base import ROOT,load_json,save_json

def check_pi():return shutil.which('pi')

def pi_setup(config,yes=False):
    if not check_pi():raise RuntimeError('Pi CLI unavailable: install Pi and verify `pi --help`')
    mid=config['model'].get('id')
    if not mid or mid=='auto':raise RuntimeError('Resolve the actual model ID with `python bench.py doctor`, then set model.id in config.json before running pi-setup')
    cfgdir=Path.home()/'.pi'/'agent';cfgdir.mkdir(parents=True,exist_ok=True)
    target=cfgdir/'models.json';data=load_json(target) if target.exists() else {'providers':{}}
    provider=config['agent']['provider']
    if provider in data.get('providers',{}) and not yes:
        raise RuntimeError(f'Pi provider {provider!r} already exists; run pi-setup --yes to replace only that provider (backup made)')
    p={'baseUrl':config['model']['base_url'].rstrip('/'),'api':'openai-completions','apiKey':'$LLM_BENCH_API_KEY','models':[{'id':mid,'name':'Local LLM Bench','reasoning':True,'input':['text'],'contextWindow':int(config['agent']['context_window']),'maxTokens':int(config['agent']['max_tokens'])}]}
    data.setdefault('providers',{})[provider]=p
    if target.exists():
        backup=cfgdir/('models.json.bak-'+datetime.datetime.now().strftime('%Y%m%d%H%M%S'))
        shutil.copy2(target,backup)
    save_json(target,data)
    return str(target)

def extract_pi_events(raw_file):
    text='';tools=0;errors=[];usage={'input':0,'output':0}
    with open(raw_file,encoding='utf-8',errors='replace') as f:
        for line in f:
            try:x=json.loads(line)
            except:continue
            if x.get('type')=='tool_execution_start':tools+=1
            if x.get('type')=='tool_execution_end' and x.get('isError'):errors.append(x.get('toolName','tool')+' failed')
            if x.get('type')=='message_end':
                msg=x.get('message',{})
                if msg.get('role')=='assistant':
                    chunks=[y.get('text','') for y in msg.get('content',[]) if isinstance(y,dict) and y.get('type')=='text']
                    if chunks:text='\n'.join(chunks)
                    u=msg.get('usage',{})
                    if u:usage={'input':usage['input']+int(u.get('input',0)),'output':usage['output']+int(u.get('output',0))}
            if x.get('type')=='agent_settled' and x.get('aborted'):errors.append('Agent aborted')
    return {'text':text,'tool_calls':tools,'tool_errors':errors[-20:],'usage':usage}

def agent_run(config,case,workspace,run_dir):
    if not check_pi():raise RuntimeError('Pi binary not found')
    provider=config['agent']['provider'];mid=config['model']['id']
    if mid=='auto':raise RuntimeError('Pi Agent requires concrete model.id and pi-setup')
    raw=run_dir/'agent_events';raw.mkdir(exist_ok=True)
    rawfile=raw/(case['id']+'.jsonl');errfile=raw/(case['id']+'.stderr.txt')
    cmd=['pi','--mode','json','--provider',provider,'--model',mid,
         '--no-session','--no-extensions','--no-mcp','--no-skills','--no-context-files','--no-prompt-templates','--no-approve','--tools','read,bash,edit,write']
    if config['agent'].get('thinking'):cmd+=['--thinking',config['agent']['thinking']]
    cmd+=['--',case['prompt']]
    env=dict(os.environ,LLM_BENCH_API_KEY=config['model'].get('api_key','none'))
    t=time.monotonic()
    with open(rawfile,'w',encoding='utf-8') as out,open(errfile,'w',encoding='utf-8') as err:
        try:
            p=subprocess.run(cmd,cwd=workspace,env=env,stdout=out,stderr=err,timeout=config['agent']['timeout_seconds'])
        except subprocess.TimeoutExpired:
            return {'text':'','elapsed_s':round(time.monotonic()-t,2),'error':'Agent timeout','tool_calls':0,'usage':{},'events_path':str(rawfile.relative_to(run_dir))}
    events=extract_pi_events(rawfile)
    if p.returncode!=0:events['error']=f'Pi exit code {p.returncode}: '+errfile.read_text(encoding='utf-8')[-1000:]
    events['elapsed_s']=round(time.monotonic()-t,2)
    events['events_path']=str(rawfile.relative_to(run_dir))
    return events

def pi_judge(config,batch,prompt):
    if not check_pi():raise RuntimeError('Pi binary missing')
    jc=config['judge'];provider=jc.get('provider');mid=jc.get('model')
    if not provider or not mid:raise RuntimeError('Judge provider/model not configured')
    cmd=['pi','--print','--no-session','--no-tools','--no-extensions','--no-mcp','--no-skills','--no-context-files','--no-prompt-templates','--no-approve', '--provider',provider,'--model',mid]
    if jc.get('thinking'):cmd+=['--thinking',jc['thinking']]
    cmd+=['--',prompt]
    t=time.monotonic()
    p=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=jc.get('timeout_seconds',180))
    if p.returncode:raise RuntimeError('Pi judge error: '+p.stderr[-1200:])
    return {'text':p.stdout,'elapsed_s':round(time.monotonic()-t,2),'stderr':p.stderr[-400:]}
