"""Single deterministic runner for CLI and local web UI."""
from __future__ import annotations
from pathlib import Path
import json,os,sys,subprocess,shutil,uuid,datetime,time,traceback,difflib,collections,hashlib
from .base import ROOT,CATEGORIES,load_json,save_json,read_config,cases,fingerprint,safe_id,parse_json_text
from .client import model_id,call
from .scoring import score_direct,score_agent
from .pi import agent_run,pi_judge

SMOKE=['CODE-001','CODE-002','CODE-011','CODE-016','CODE-020','AGENT-001','REASON-001','REASON-013','INSTRUCT-001','CONTEXT-001','CHAT-001','CHAT-005']
def selected(suite,only=None):
    collection=cases()
    if only:
        requested={s.strip() for s in only.split(',') if s.strip()}
        unknown=requested-{x['id'] for x in collection}
        if unknown:raise ValueError('Unknown case IDs: '+','.join(sorted(unknown)))
        return [x for x in collection if x['id'] in requested]
    return [x for x in collection if suite=='standard' or x['id'] in SMOKE]

def now():return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def run_dir_for(key):
    if not safe_id(key):raise ValueError('Unsafe run id')
    return ROOT/'results'/key

def latest():
    dirs=[p for p in (ROOT/'results').iterdir() if p.is_dir() and (p/'manifest.json').is_file()]
    return sorted(dirs,key=lambda d:d.stat().st_mtime)[-1] if dirs else None

def process_case(config,mid,case,rundir,skip_agent=False):
    k=case['kind'];result={'id':case['id'],'category':case['category'],'kind':k,'started_at':now()}
    if k.startswith('agent'):
        if skip_agent or not config['agent']['enabled']:
            result.update(status='skipped',error='Agent disabled by configuration or --skip-agent');return result
        workspace=rundir/'workspaces'/case['id'];shutil.copytree(ROOT/'fixtures'/case['fixture'],workspace)
        try:
            response=agent_run(config,case,workspace,rundir)
            result['response']=response
            if response.get('error'):
                result.update(status='error',error=response['error']);return result
            grade=score_agent(case,workspace)
            result.update(status='pending_judge' if k=='agent_judge' else 'scored',score=grade['score'],auto_score=grade['score'],grade=grade)
        except Exception as exc:result.update(status='error',error=str(exc))
    else:
        try:
            response=call(config,mid,case)
            result['response']=response
            if not response['text'].strip():
                result.update(status='scored',score=0,grade={'kind':'empty_response','score':0,'error':'Empty final response (possibly exhausted thinking budget)'})
            else:
                grade=score_direct(case,response['text'],rundir)
                if grade.get('score') is None and grade['kind']!='judge':result.update(status='error',error=grade.get('error','Grader unavailable'))
                else:result.update(status='pending_judge' if k=='judge' else 'scored',score=grade['score'],auto_score=grade.get('score'),grade=grade)
        except Exception as exc:result.update(status='error',error=str(exc))
    result['finished_at']=now()
    return result

def safe_manifest_config(config):
    out=json.loads(json.dumps(config))
    if 'api_key' in out['model']:out['model']['api_key']='***' if out['model']['api_key'] not in ('none','') else 'none'
    return out

def run(suite='smoke',run_id=None,only=None,skip_agent=False,skip_judge=False,resume=False):
    config=read_config()
    mid=model_id(config)
    if config['model']['id']=='auto':
        config['model']['id']=mid # Pi needs concrete ID; config.json remains unchanged unless user saves it.
    all_cases=selected(suite,only)
    if not all_cases:raise RuntimeError('No cases selected')
    if not run_id:run_id=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:5]
    directory=run_dir_for(run_id)
    if directory.exists() and not resume:raise FileExistsError('Run directory exists: '+str(directory))
    if resume:
        meta=load_json(directory/'manifest.json')
        if meta['case_ids']!=[x['id'] for x in all_cases] or meta['model_id']!=mid:raise RuntimeError('Resume suite/model mismatch. Use identical arguments and model ID.')
    else:
        directory.mkdir(parents=True,exist_ok=False)
        suite_bytes=(ROOT/'cases/quality-v1.jsonl').read_bytes()
        meta={'run_id':run_id,'suite':suite,'model_id':mid,'label':config['model']['label'],'case_ids':[x['id'] for x in all_cases], 'suite_sha256':hashlib.sha256(suite_bytes).hexdigest(), 'config':safe_manifest_config(config),'started_at':now(),'status':'running','updated_at':now()}
        save_json(directory/'manifest.json',meta)
    (directory/'responses').mkdir(exist_ok=True)
    total=len(all_cases)
    for idx,case in enumerate(all_cases,1):
        target=directory/'responses'/(case['id']+'.json')
        if target.exists():
            print(f'[{idx}/{total}] {case["id"]} already saved; skip',flush=True);continue
        print(f'[{idx}/{total}] {case["id"]} {case["title"]}',flush=True)
        result=process_case(config,mid,case,directory,skip_agent)
        save_json(target,result)
        meta['updated_at']=now();meta['current']=case['id'];meta['completed']=idx;save_json(directory/'manifest.json',meta)
        print('  =>',result['status'],result.get('score',''),result.get('error','')[:120],flush=True)
        from .report import build_report
        build_report(directory)
    meta['status']='awaiting_judge';meta['updated_at']=now();save_json(directory/'manifest.json',meta)
    if not skip_judge and config['judge']['enabled']:
        print('Running Pi cloud judge...',flush=True)
        judge(directory,config)
    elif not skip_judge and not config['judge']['enabled']:
        print('Judge disabled: pending semantic scores will remain unscored. Configure judge then `python bench.py judge latest`.',flush=True)
    from .report import build_report
    build_report(directory)
    return directory

def find_case(caseid):return next(x for x in cases() if x['id']==caseid)

def diff_workspace(rundir,case):
    src=ROOT/'fixtures'/case['fixture'];dst=rundir/'workspaces'/case['id']
    pieces=[]
    for p in sorted(dst.rglob('*')):
        if not p.is_file() or '__pycache__' in p.parts:continue
        rel=p.relative_to(dst)
        if rel.suffix not in ('.py','.md','.json','.js','.ts','.yaml'):continue
        old=(src/rel).read_text(encoding='utf-8',errors='replace').splitlines() if (src/rel).is_file() else []
        new=p.read_text(encoding='utf-8',errors='replace').splitlines()
        if new==old:continue
        delta='\n'.join(difflib.unified_diff(old,new,fromfile='before/'+str(rel),tofile='after/'+str(rel),lineterm=''))
        pieces.append(delta)
    return '\n'.join(pieces)

def judge_payload(rundir,case,res):
    prompt=case['prompt'];response=res.get('response',{})
    obj={'id':case['id'],'prompt':prompt,'answer':response.get('text',''),'reference':case.get('reference',''),'criteria':case['rubric']}
    if case['kind']=='agent_judge':
        patch=diff_workspace(rundir,case)
        if len(patch)>7500:
            obj['evidence_truncated']=True
            obj['patch']=patch[:6000]+'\n[...patch truncated; do not award confident high marks without enough evidence...]'
        else:obj['patch']=patch
        obj['auto_test_score']=res.get('auto_score')
    return obj

def judge_batches(config,rundir):
    pending=[]
    for caseid in load_json(rundir/'manifest.json')['case_ids']:
        c=find_case(caseid);path=rundir/'responses'/(caseid+'.json')
        if not path.exists():continue
        res=load_json(path)
        if res['status'] in ('pending_judge',) and (res.get('response',{}).get('text','').strip() or c['kind']=='agent_judge'):pending.append(judge_payload(rundir,c,res))
    batches=[];batch=[];size=0;maxchars=int(config['judge']['max_batch_chars']);maxcases=int(config['judge']['max_cases_per_batch'])
    for p in pending:
        chars=len(json.dumps(p,ensure_ascii=False))
        if batch and (size+chars>maxchars or len(batch)>=maxcases):batches.append(batch);batch=[];size=0
        batch.append(p);size+=chars
        if len(batch)>=maxcases:batches.append(batch);batch=[];size=0
    if batch:batches.append(batch)
    return batches

def judge(rundir=None,config=None):
    directory=latest() if rundir is None or rundir=='latest' else Path(rundir)
    if directory is None:raise RuntimeError('No previous run')
    if not directory.exists():directory=run_dir_for(str(rundir))
    if config is None:config=read_config()
    if not config['judge'].get('provider') or not config['judge'].get('model'):raise RuntimeError('Set judge.provider and judge.model in config.json, then try again')
    from .report import build_report
    batches=judge_batches(config,directory)
    jdir=directory/'judge';jdir.mkdir(exist_ok=True)
    for bidx,cases_ in enumerate(batches,1):
        # Model name intentionally excluded from batch data. Cache keyed on evidence & rubric & judge identity.
        schema={'schema':'llm-bench.judge.v1','batch_id':f'batch-{bidx:03}','cases':cases_}
        cachekey=fingerprint({'judge':config['judge']['provider']+'/'+config['judge']['model'],'thinking':config['judge'].get('thinking'),'batch':schema})
        inputfile=jdir/(f'batch-{bidx:03}-{cachekey}.input.json');outputfile=jdir/(f'batch-{bidx:03}-{cachekey}.output.json')
        save_json(inputfile,schema)
        if outputfile.exists():
            parsed=load_json(outputfile)
            print(f'  judge batch {bidx} cache hit',flush=True)
        else:
            instruction=(ROOT/'.agents/skills/llm-bench/judge_protocol.md').read_text(encoding='utf-8')
            fullprompt=instruction+'\n\nINPUT_JSON:\n'+json.dumps(schema,ensure_ascii=False)
            print(f'  judge batch {bidx}, {len(cases_)} cases, {len(fullprompt)} chars',flush=True)
            try:
                r=pi_judge(config,schema,fullprompt)
                (jdir/(f'batch-{bidx:03}-{cachekey}.raw.txt')).write_text(r['text'],encoding='utf-8')
                parsed=parse_json_text(r['text'])
                validate_judge(parsed,schema)
                save_json(outputfile,parsed)
                (jdir/(f'batch-{bidx:03}-{cachekey}.metadata.json')).write_text(json.dumps({'elapsed_s':r['elapsed_s'],'judge_provider':config['judge']['provider'],'judge_model':config['judge']['model'],'thinking':config['judge'].get('thinking')},ensure_ascii=False,indent=2))
            except Exception as e:
                save_json(jdir/(f'batch-{bidx:03}-{cachekey}.error.json'),{'error':str(e),'at':now()})
                print('  WARNING: judge batch failed:',str(e)[:200],flush=True)
                continue
        validate_judge(parsed,schema)
        for scored in parsed['results']:
            id=scored['id'];path=directory/'responses'/(id+'.json')
            result=load_json(path);item=find_case(id)
            values=scored['scores'];criterion_ids=[c['id'] for c in item['rubric']]
            normalized=round(100*sum(values[k] for k in criterion_ids)/(3*len(criterion_ids)),2)
            result['judge']={'scores':values,'score':normalized,'flags':scored.get('flags',[]),'reason':scored.get('reason',''),'model':config['judge']['provider']+'/'+config['judge']['model'],'thinking':config['judge'].get('thinking')}
            if 'insufficient_evidence' in result['judge']['flags'] or 'missing_context' in result['judge']['flags']:
                result.update(status='needs_review',score=None)
            else:
                if item['kind']=='agent_judge':
                    result['score']=round(result.get('auto_score',0)*0.85+normalized*0.15,2)
                else:result['score']=normalized
                result['status']='scored'
            save_json(path,result)
        build_report(directory)
    meta=load_json(directory/'manifest.json')
    remaining=[x for x in meta['case_ids'] if (directory/'responses'/(x+'.json')).is_file() and load_json(directory/'responses'/(x+'.json'))['status']=='pending_judge']
    meta['status']='awaiting_judge' if remaining else 'finished'
    meta['updated_at']=now();save_json(directory/'manifest.json',meta)
    build_report(directory)
    return directory

def validate_judge(result,batch):
    if result.get('schema')!='llm-bench.judge-result.v1' or result.get('batch_id')!=batch['batch_id']:raise ValueError('Judge output has wrong schema or batch ID')
    if not isinstance(result.get('results'),list):raise ValueError('Missing results array')
    expected={x['id']:x for x in batch['cases']}
    if set(x.get('id') for x in result['results'])!=set(expected):raise ValueError('Wrong or duplicated result IDs')
    for x in result['results']:
        scores=x.get('scores',{});keys={c['id'] for c in expected[x['id']]['criteria']}
        if set(scores)!=keys or not all(isinstance(v,int) and not isinstance(v,bool) and 0<=v<=3 for v in scores.values()):raise ValueError('Invalid scores for '+x['id'])
        if not isinstance(x.get('flags',[]),list) or not isinstance(x.get('reason',''),str):raise ValueError('Invalid flags/reason')
