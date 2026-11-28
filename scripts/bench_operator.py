#!/usr/bin/env python3
"""Small, standard-library-only control interface for Pi's benchmark skill.

This helper does not grade answers. It configures and launches existing runners,
then returns compact JSON status to conserve the parent agent's context.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'config.json'
RESULTS = ROOT / 'results'
JOBS = RESULTS / '.bench-jobs'


def now():
    return dt.datetime.now().astimezone().isoformat(timespec='seconds')


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def public_config():
    c = load(CONFIG)
    out = json.loads(json.dumps(c))
    if 'api_key' in out.get('model', {}):
        out['model']['api_key'] = '***' if out['model']['api_key'] not in ('none', '') else out['model']['api_key']
    return out


def recent_quality(limit=5):
    if not RESULTS.is_dir():
        return []
    paths = [p for p in RESULTS.iterdir() if p.is_dir() and (p / 'manifest.json').exists()]
    out=[]
    for p in sorted(paths, key=lambda p:p.stat().st_mtime, reverse=True)[:limit]:
        try:
            m=load(p/'manifest.json')
            summary=load(p/'results.json').get('summary', {}) if (p/'results.json').exists() else {}
            out.append(dict(run_id=p.name, suite=m.get('suite'), status=m.get('status'),
                            completed=m.get('completed'), total=len(m.get('case_ids',[])),
                            model_id=m.get('model_id'), score=summary.get('overall'),
                            scored=summary.get('scored'), pending=summary.get('pending'),
                            errors=summary.get('errors'), report=str((p/'report.html').relative_to(ROOT))))
        except (OSError, ValueError, KeyError):
            continue
    return out


def recent_tool(limit=5):
    base=RESULTS/'tool-eval-bench'
    if not base.is_dir():return []
    out=[]
    for p in sorted(base.iterdir(),key=lambda p:p.stat().st_mtime,reverse=True):
        if not p.is_dir() or not (p/'summary.json').exists():continue
        try:
            s=load(p/'summary.json')
            out.append(dict(run_id=p.name,status=s.get('status'),suite=s.get('suite'),
                            model_id=s.get('model_id'),score=s.get('final_score'),
                            total=s.get('total_scenarios'),summary=str((p/'summary.json').relative_to(ROOT))))
            if len(out)>=limit:break
        except (ValueError,OSError):continue
    return out


def inspect():
    cfg=public_config()
    model=cfg['model']; judge=cfg.get('judge',{})
    model_id=str(model.get('id','auto'))
    registry=Path.home()/'.pi'/'agent'/'models.json'
    reg=False
    if registry.exists():
        try:
            reg=bool(load(registry).get('providers',{}).get(cfg.get('agent',{}).get('provider','llm-bench-local')))
        except (OSError,ValueError):pass
    return {'root':str(ROOT),'python':sys.version.split()[0],
        'dependencies':{'pi':bool(shutil.which('pi')),'node':bool(shutil.which('node')),
                        'tool_eval_installed':bool(shutil.which('tool-eval-bench') or (ROOT/'.tools/tool-eval-bench/bin/tool-eval-bench').exists()),
                        'pi_local_provider_registered':reg},
        'model':{'base_url':model.get('base_url'),'id':model_id,'label':model.get('label')},
        'generation':cfg.get('generation',{}),
        'agent':{'enabled':cfg.get('agent',{}).get('enabled'), 'provider':cfg.get('agent',{}).get('provider')},
        'judge':{'enabled':judge.get('enabled'), 'provider':judge.get('provider'), 'model':judge.get('model'),
                 'configured':bool(judge.get('provider') and judge.get('model'))},
        'recent_quality':recent_quality(3),'recent_tool':recent_tool(3),
        'instructions':{'skill':'skills/benchmark/SKILL.md','pi_project_skill':'.pi/skills/benchmark/SKILL.md',
                        'verify_endpoint':'python3 bench.py doctor','register_pi_provider':'python3 bench.py pi-setup'}}


def configure(args):
    cfg=load(CONFIG)
    changes=[]
    spec=[('base_url','model','base_url'),('model_id','model','id'),('label','model','label'),
          ('reasoning_effort','generation','reasoning_effort'),('temperature','generation','temperature'),
          ('sampling_policy','generation','sampling_policy'),
          ('max_tokens','generation','max_completion_tokens'),
          ('judge_provider','judge','provider'),('judge_model','judge','model'),
          ('judge_thinking','judge','thinking'),('judge_enabled','judge','enabled'),
          ('agent_enabled','agent','enabled')]
    for arg,section,key in spec:
        value=getattr(args,arg,None)
        if value is None:continue
        if arg=='base_url':
            u=urlparse(value)
            if u.scheme not in ('http','https') or not u.netloc or u.username or u.password or u.query or u.fragment:
                raise ValueError('base URL must be http(s)://host:port[/v1] with no credentials or query')
        if arg=='temperature' and not (0<=value<=2):raise ValueError('temperature must be between 0 and 2')
        if arg=='max_tokens' and value<128:raise ValueError('max-tokens must be >=128')
        if arg=='reasoning_effort' and value not in ('none','minimal','low','medium','high','xhigh','max','auto'):
            raise ValueError('unsupported reasoning effort')
        if cfg[section].get(key)!=value:
            changes.append({'field':f'{section}.{key}', 'from':cfg[section].get(key), 'to':value})
            cfg[section][key]=value
    if cfg['judge'].get('enabled') and not (cfg['judge'].get('provider') and cfg['judge'].get('model')):
        raise ValueError('Judge enabled but provider/model missing: specify both before enabling')
    if not changes:
        return {'changed':False,'config':public_config()}
    if args.dry_run:
        return {'changed':False,'dry_run':True,'proposed_changes':changes}
    backups=ROOT/'.config-backups'
    backups.mkdir(exist_ok=True)
    backup=backups/(f'config-{dt.datetime.now().strftime("%Y%m%d-%H%M%S")}-{uuid.uuid4().hex[:4]}.json')
    shutil.copy2(CONFIG,backup)
    dump(CONFIG,cfg)
    return {'changed':True,'changes':changes,'backup':str(backup.relative_to(ROOT)),
            'note':'If model.id or base_url changed, re-run `python3 bench.py pi-setup` before Agent evaluation.'}


def summarize(target='latest',kind='quality',max_failures=8):
    if target != 'latest' and not safe_name(target):
        raise ValueError('invalid run ID')
    if kind=='tool':
        items=recent_tool(1) if target=='latest' else []
        folder=RESULTS/'tool-eval-bench'/(items[0]['run_id'] if items and target=='latest' else target)
        f=folder/'summary.json'
        if not f.is_file():raise FileNotFoundError(str(f))
        s=load(f)
        return {'type':'tool','status':s.get('status'),'run_id':folder.name,
                'score':s.get('final_score'),'total':s.get('total_scenarios'),
                'rating':s.get('rating'),'safety_warnings':s.get('safety_warnings'),
                'exit_code':s.get('exit_code'), 'path':str(f.relative_to(ROOT)),
                'log':str((folder/'run.log').relative_to(ROOT))}
    items=recent_quality(1) if target=='latest' else []
    folder=RESULTS/(items[0]['run_id'] if items and target=='latest' else target)
    if not (folder/'manifest.json').is_file():raise FileNotFoundError(str(folder/'manifest.json'))
    manifest=load(folder/'manifest.json'); results=load(folder/'results.json') if (folder/'results.json').is_file() else {}
    categories=results.get('summary',{}).get('categories',{})
    rows=[]
    for cid in manifest.get('case_ids',[]):
        path=folder/'responses'/(cid+'.json')
        if not path.exists():rows.append({'id':cid,'status':'not_started'});continue
        try:
            r=load(path)
            if r.get('status')!='scored' or (isinstance(r.get('score'),(int,float)) and r['score']<75):
                row={'id':cid,'status':r.get('status'),'score':r.get('score')}
                if r.get('error'):row['error']=str(r['error'])[:280]
                if r.get('judge',{}).get('reason'):row['reason']=str(r['judge']['reason'])[:220]
                rows.append(row)
        except (OSError,ValueError):rows.append({'id':cid,'status':'unreadable'})
    priority={'error':0,'unreadable':0,'skipped':1,'needs_review':2,'pending_judge':3,'not_started':3,'scored':4}
    rows.sort(key=lambda x:(priority.get(x['status'],5), x.get('score') or 0))
    return {'type':'quality','run_id':folder.name,'model_id':manifest.get('model_id'),
            'status':manifest.get('status'),'suite':manifest.get('suite'),
            'overall':results.get('summary',{}).get('overall'),
            'scored':results.get('summary',{}).get('scored'),'total':len(manifest.get('case_ids',[])),
            'pending':results.get('summary',{}).get('pending'), 'errors':results.get('summary',{}).get('errors'),
            'categories':{k:{'score':v.get('score'),'scored':v.get('scored'),'total':v.get('total')} for k,v in categories.items()},
            'attention_cases':rows[:max_failures],
            'remaining_attention_count':max(0,len(rows)-max_failures),
            'report':str((folder/'report.html').relative_to(ROOT)),
            'results':str((folder/'results.json').relative_to(ROOT))}


def safe_name(s):
    return bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,90}',s)) and '..' not in s


def commands_for(kind,suite,run_id,target,judge_mode='configured'):
    if kind=='quality':
        if suite not in ('smoke','standard'):raise ValueError('quality suite must be smoke|standard')
        cmd=[sys.executable,str(ROOT/'bench.py'),'run','--suite',suite,'--run-id',run_id]
        if judge_mode in ('session','none'):cmd.append('--skip-judge')
        return cmd
    if kind=='tool':
        if suite not in ('smoke','standard','hard','zh'):raise ValueError('tool suite must be smoke|standard|hard|zh')
        return [sys.executable,str(ROOT/'scripts/tool_eval_bridge.py'),'run','--suite',suite,'--run-id',run_id]
    if kind=='judge':
        if target is None or not safe_name(target):raise ValueError('judge requires explicit --target run ID')
        return [sys.executable,str(ROOT/'bench.py'),'judge',target]
    raise ValueError('unknown task kind')


def launch(args):
    rid=args.run_id or (dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:5])
    if not safe_name(rid):raise ValueError('invalid run ID')
    cmd=commands_for(args.kind,args.suite,rid,args.target,getattr(args,'judge_mode','configured'))
    if args.kind=='judge' and not (RESULTS/args.target/'manifest.json').is_file():
        raise FileNotFoundError('Cannot judge: target quality run not found: '+args.target)
    if args.kind=='quality' and (RESULTS/rid).exists():raise FileExistsError('quality run exists; will not overwrite')
    if args.kind=='tool' and (RESULTS/'tool-eval-bench'/rid).exists():raise FileExistsError('tool-eval run exists; will not overwrite')
    jid=args.kind+'-'+dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:5]
    log=JOBS/(jid+'.log'); meta=JOBS/(jid+'.json')
    job={'job_id':jid,'kind':args.kind,'suite':args.suite if args.kind!='judge' else None,
         'run_id':rid if args.kind!='judge' else args.target,
         'status':'queued','created_at':now(), 'command':cmd, 'log':str(log.relative_to(ROOT))}
    dump(meta,job)
    with log.open('w',encoding='utf-8') as f:
        p=subprocess.Popen([sys.executable, '-u', str(Path(__file__).resolve()), '_worker',jid],
            cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,start_new_session=True,stdin=subprocess.DEVNULL)
    # The worker records its own PID to avoid a parent/child metadata race.
    return {'job_id':jid,'status':'queued','run_id':job['run_id'], 'log':job['log'],
            'wait_command':f'python3 scripts/bench_operator.py wait {jid} --timeout 90',
            'status_command':f'python3 scripts/bench_operator.py job {jid}'}


def worker(jid):
    if not safe_name(jid):raise ValueError('Invalid job id')
    meta=JOBS/(jid+'.json')
    job=load(meta)
    job['status']='running';job['pid']=os.getpid();job['started_at']=now();dump(meta,job)
    try:
        import fcntl
        JOBS.mkdir(parents=True,exist_ok=True)
        with (JOBS/'.run.lock').open('a+') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise RuntimeError('another benchmark job is running; try later')
            ret=subprocess.call(job['command'],cwd=ROOT)
        job=load(meta);job['exit_code']=ret;job['status']='finished' if ret==0 else 'failed'
    except Exception as ex:
        job=load(meta);job['exit_code']=1;job['status']='failed';job['error']=str(ex)
    job['finished_at']=now();dump(meta,job)
    return 0 if job['status']=='finished' else 1


def job_status(jid):
    if not safe_name(jid):raise ValueError('Invalid job id')
    path=JOBS/(jid+'.json')
    if not path.is_file():raise FileNotFoundError(str(path))
    job=load(path)
    if job.get('status') in ('queued','running'):
        pid=job.get('pid')
        if isinstance(pid,int):
            try:
                os.kill(pid,0)
                # Linux `/proc` state Z denotes a process that already exited.
                stat=Path(f'/proc/{pid}/stat')
                if stat.is_file() and stat.read_text().split(') ',1)[1][0]=='Z':
                    job['note']='worker exited unexpectedly; check log'
            except ProcessLookupError:
                job['note']='worker exited unexpectedly; check log'
            except (PermissionError,OSError,IndexError):pass
    if job.get('kind')=='quality':
        manifest=RESULTS/job['run_id']/'manifest.json'
        if manifest.is_file():
            d=load(manifest);job['progress']={'completed':d.get('completed',0),'total':len(d.get('case_ids',[])),'case':d.get('current')}
    return job


def wait_for(jid,timeout):
    end=time.monotonic()+timeout
    while True:
        s=job_status(jid)
        if s['status'] in ('finished','failed'):return s
        if s.get('note'):return s
        if time.monotonic()>=end:return {**s,'wait_timed_out':True}
        time.sleep(min(2,max(0.1,end-time.monotonic())))


def main(argv=None):
    p=argparse.ArgumentParser(description='Pi-friendly control & compact JSON for LLM Bench')
    sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('inspect')
    hist=sub.add_parser('history');hist.add_argument('--limit',type=int,default=6)
    summary=sub.add_parser('summary');summary.add_argument('target',nargs='?',default='latest')
    summary.add_argument('--kind',choices=['quality','tool'],default='quality')
    summary.add_argument('--max-failures',type=int,default=8)
    conf=sub.add_parser('configure');conf.add_argument('--base-url');conf.add_argument('--model-id');conf.add_argument('--label')
    conf.add_argument('--reasoning-effort');conf.add_argument('--temperature',type=float);conf.add_argument('--max-tokens',type=int)
    conf.add_argument('--sampling-policy',choices=('client','server-defaults'))
    conf.add_argument('--judge-provider');conf.add_argument('--judge-model');conf.add_argument('--judge-thinking')
    conf.add_argument('--judge-enabled',type=lambda x: {'true':True,'false':False}[x.lower()],choices=[True,False])
    conf.add_argument('--agent-enabled',type=lambda x: {'true':True,'false':False}[x.lower()],choices=[True,False])
    conf.add_argument('--dry-run',action='store_true')
    start=sub.add_parser('launch');start.add_argument('kind',choices=['quality','tool','judge'])
    start.add_argument('--suite',default='smoke');start.add_argument('--run-id');start.add_argument('--target')
    start.add_argument('--judge-mode',choices=['session','configured','none'],default='configured',
                       help='session: current Pi judges after the run; configured: pinned cloud Pi; none: leave pending')
    status=sub.add_parser('job');status.add_argument('job_id')
    w=sub.add_parser('wait');w.add_argument('job_id');w.add_argument('--timeout',type=int,default=90)
    worker_p=sub.add_parser('_worker');worker_p.add_argument('job_id')
    args=p.parse_args(argv)
    try:
        if args.action=='inspect':val=inspect()
        elif args.action=='history':val={'quality':recent_quality(args.limit),'tool':recent_tool(args.limit)}
        elif args.action=='summary':val=summarize(args.target,args.kind,args.max_failures)
        elif args.action=='configure':val=configure(args)
        elif args.action=='launch':val=launch(args)
        elif args.action=='job':val=job_status(args.job_id)
        elif args.action=='wait':val=wait_for(args.job_id,args.timeout)
        elif args.action=='_worker':return worker(args.job_id)
        else:raise ValueError(args.action)
        print(json.dumps(val,ensure_ascii=False,indent=2))
        if args.action=='wait' and val.get('status')=='failed':return 2
        if args.action=='wait' and val.get('wait_timed_out'):return 3
        return 0
    except (RuntimeError,ValueError,FileNotFoundError,KeyError,OSError) as ex:
        print(json.dumps({'error':str(ex),'action':args.action},ensure_ascii=False),file=sys.stderr)
        return 1

if __name__=='__main__':raise SystemExit(main())
