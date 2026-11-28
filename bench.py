#!/usr/bin/env python3
"""LLM Bench: python bench.py {doctor|pi-setup|run|judge|report|serve|list}."""
import argparse,sys,shutil,os
from pathlib import Path
from benchcore.base import ROOT,read_config,save_json,cases
from benchcore.client import models,model_id
from benchcore.pi import pi_setup
from benchcore.runner import run,judge,latest,run_dir_for
from benchcore.report import build_report

def main(argv=None):
    parser=argparse.ArgumentParser(description='Local LLM Bench · quality suite v1.0')
    sp=parser.add_subparsers(dest='command',required=True)
    sp.add_parser('doctor',help='Check model endpoint, models, Node.js and Pi setup')
    setup=sp.add_parser('pi-setup',help='Register a dedicated local Pi provider without replacing existing providers')
    setup.add_argument('--yes',action='store_true',help='Allow replacing existing llm-bench-local provider entry (backup made)')
    r=sp.add_parser('run',help='Run tasks, locally grade, optionally invoke Pi cloud judge')
    r.add_argument('--suite',choices=['smoke','standard'],default='smoke')
    r.add_argument('--only',help='Comma-separated case IDs for targeted validation')
    r.add_argument('--run-id',help='Friendly fixed ID for web UI / resumption')
    r.add_argument('--skip-agent',action='store_true')
    r.add_argument('--skip-judge',action='store_true')
    r.add_argument('--resume',action='store_true')
    j=sp.add_parser('judge',help='Run Pi cloud judgment on pending open-ended cases')
    j.add_argument('run_id',nargs='?',default='latest')
    rp=sp.add_parser('report',help='Regenerate standalone HTML report')
    rp.add_argument('run_id',nargs='?',default='latest')
    sp.add_parser('list',help='Show 70 cases in suite')
    web=sp.add_parser('serve',help='Start the web dashboard')
    web.add_argument('--host',choices=('0.0.0.0','127.0.0.1'),default='0.0.0.0',help='Listen address (default: %(default)s)')
    web.add_argument('--port',type=int,default=18765,help='HTTP port (default: %(default)s)')
    a=parser.parse_args(argv)
    try:
        if a.command=='doctor':
            cfg=read_config()
            print('Python:',sys.version.split()[0])
            print('Model endpoint:',cfg['model']['base_url'])
            try:
                available=models(cfg);print('GET /v1/models:',available)
                print('Resolved model:',model_id(cfg))
            except Exception as ex:print('Endpoint ERROR:',ex)
            print('Node.js:',shutil.which('node') or 'MISSING (5 JS tests unavailable)')
            print('Pi:',shutil.which('pi') or 'MISSING (Agent and judge unavailable)')
            print('Agent enabled:',cfg['agent']['enabled'])
            print('Cloud judge:',cfg['judge']['provider']+'/'+cfg['judge']['model'] if cfg['judge']['enabled'] else 'disabled (pending until configured)')
            return 0
        if a.command=='pi-setup':
            cfg=read_config()
            if cfg['model']['id']=='auto':
                cfg['model']['id']=model_id(cfg)
                save_json(ROOT/'config.json',cfg)
                print('Resolved and stored model ID:',cfg['model']['id'])
            path=pi_setup(cfg,a.yes);print('Updated Pi model registry:',path)
            print('Run `pi --list-models llm-bench-local` to confirm.')
            return 0
        if a.command=='run':
            p=run(a.suite,a.run_id,a.only,a.skip_agent,a.skip_judge,a.resume)
            print('Report:',p/'report.html');return 0
        if a.command=='judge':
            p=judge(a.run_id);print('Report:',p/'report.html');return 0
        if a.command=='report':
            p=latest() if a.run_id=='latest' else run_dir_for(a.run_id)
            if p is None:raise RuntimeError('No runs exist')
            print('Report:',build_report(p));return 0
        if a.command=='list':
            for c in cases():print(f'{c["id"]:12} {c["category"]:12} {c["difficulty"]:7} {c["kind"]:12} {c["title"]}')
            return 0
        if a.command=='serve':
            from benchcore.webserver import serve
            serve(a.port,a.host);return 0
    except (KeyboardInterrupt,Exception) as ex:
        print(f'ERROR: {type(ex).__name__}: {ex}',file=sys.stderr)
        return 130 if isinstance(ex,KeyboardInterrupt) else 1
    return 0

if __name__=='__main__':raise SystemExit(main())
