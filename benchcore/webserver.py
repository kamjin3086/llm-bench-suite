"""Dashboard for trusted LANs. Not an internet-facing app."""
from __future__ import annotations
import json,os,sys,subprocess,threading,datetime,uuid,urllib.parse,time,traceback
from ipaddress import ip_address, ip_network
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from .base import ROOT,save_json,read_config,safe_id,load_json,cases
from .runner import latest,run_dir_for
from .client import models
from .archive import archive, compare, MAX_COMPARE
from .repeats import repeat_summary

CURRENT={'proc':None,'run_id':None,'started':None}
LOCK=threading.Lock()
LAN_NETWORKS=tuple(map(ip_network,('127.0.0.0/8','10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')))

def lan_host_allowed(peer,local,port,host):
    if not any(ip_address(peer) in net for net in LAN_NETWORKS):return False
    return host==f'{local}:{port}' or (local=='127.0.0.1' and host==f'localhost:{port}')

def is_loopback_endpoint(url):
    try:
        endpoint=urllib.parse.urlsplit(url)
        return (endpoint.scheme=='http' and endpoint.hostname in ('127.0.0.1','localhost','::1')
                and endpoint.username is None and endpoint.port is not None)
    except ValueError:return False

class Handler(BaseHTTPRequestHandler):
    def reply(self,data,status=200,ctype='application/json; charset=utf-8'):
        raw=data.encode('utf-8') if isinstance(data,str) else json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.end_headers();self.wfile.write(raw)
    def lan_access(self):
        local,port=self.connection.getsockname()
        return lan_host_allowed(self.client_address[0],local,port,self.headers.get('Host','').lower())

    def do_GET(self):
        url=urllib.parse.urlsplit(self.path)
        p=url.path
        try:
            if not self.lan_access():return self.reply({'error':'请从本机或局域网使用服务器 IP 访问'},403)
            assets={'/':'index.html','/archive.css':'archive.css','/archive.js':'archive.js'}
            if p in assets:
                content_types={'/':'text/html','/archive.css':'text/css','/archive.js':'text/javascript'}
                return self.reply((ROOT/'web'/assets[p]).read_text(encoding='utf-8'),ctype=content_types[p]+'; charset=utf-8')
            if p=='/api/archive':
                rows=archive(ROOT/'results',limit=None,history=ROOT/'benchmark-history')
                return self.reply({'runs':rows[:100],'max_compare':MAX_COMPARE,'repeats':repeat_summary(rows)})
            if p=='/api/compare':
                try:
                    query=urllib.parse.parse_qs(url.query,max_num_fields=MAX_COMPARE)
                    data=compare(ROOT/'results',query.get('run',[]),history=ROOT/'benchmark-history')
                except ValueError as ex:
                    return self.reply({'error':str(ex)},400)
                return self.reply(data)
            if p=='/api/config':
                cfg=read_config();cfg['model']['api_key']='***' if cfg['model'].get('api_key') not in ('','none') else cfg['model'].get('api_key','none');return self.reply(cfg)
            if p=='/api/doctor':
                cfg=read_config();data={'models':models(cfg),'pi':bool(__import__('shutil').which('pi')),'node':bool(__import__('shutil').which('node'))};return self.reply(data)
            if p=='/api/runs':
                dirs=sorted([d for d in (ROOT/'results').iterdir() if d.is_dir() and (d/'manifest.json').is_file()],key=lambda x:x.stat().st_mtime,reverse=True)[:100]
                arr=[]
                for d in dirs:
                    meta=load_json(d/'manifest.json');sumfile=d/'results.json'
                    arr.append({'run_id':d.name,'label':meta.get('label'),'model_id':meta.get('model_id'),'started_at':meta.get('started_at'),'status':meta.get('status'),'summary':load_json(sumfile).get('summary') if sumfile.exists() else {}})
                return self.reply(arr)
            if p=='/api/progress':
                with LOCK:
                    proc=CURRENT['proc'];running=bool(proc and proc.poll() is None)
                    rid=CURRENT['run_id']
                state={'running':running,'run_id':rid,'started':CURRENT['started'],'exit_code':proc.poll() if proc else None}
                if rid and not running:
                    logfile=ROOT/'web'/'logs'/(rid+'.log')
                    if logfile.is_file():state['log_tail']=logfile.read_text(encoding='utf-8',errors='replace')[-1600:]
                if rid:
                    m=run_dir_for(rid)/'manifest.json'
                    if m.is_file():
                        meta=load_json(m);state.update(current=meta.get('current'),completed=meta.get('completed',0),total=len(meta.get('case_ids',[])),status=meta.get('status'))
                return self.reply(state)
            if p.startswith('/report/'):
                rid=p[len('/report/'):]
                if not safe_id(rid):return self.reply({'error':'Invalid run ID'},400)
                f=run_dir_for(rid)/'report.html'
                return self.reply(f.read_text(encoding='utf-8'),ctype='text/html; charset=utf-8') if f.is_file() else self.reply({'error':'No report'},404)
            return self.reply({'error':'Not found'},404)
        except Exception as ex:return self.reply({'error':str(ex)},500)
    def do_POST(self):
        p=urllib.parse.urlsplit(self.path).path
        try:
            if not self.lan_access():return self.reply({'error':'请从本机或局域网使用服务器 IP 访问'},403)
            origin=self.headers.get('Origin','')
            if origin and origin!=f"http://{self.headers['Host'].lower()}":
                return self.reply({'error':'Cross-origin writes blocked'},403)
            length=int(self.headers.get('Content-Length','0'))
            if length>250_000:return self.reply({'error':'Payload too large'},413)
            req=json.loads(self.rfile.read(length)) if length else {}
            if p=='/api/config':
                old=read_config()
                if not isinstance(req,dict) or not all(isinstance(req.get(k),dict) for k in ('model','generation','agent','judge')):
                    return self.reply({'error':'Invalid config structure'},400)
                if req['model'].get('api_key')=='***':req['model']['api_key']=old['model']['api_key']
                # Preserve known sections and enforce scalar types / no unknown arbitrary commands.
                for key in ('model','generation','agent','judge'):
                    for field,v in old[key].items():
                        if field not in req[key] or isinstance(req[key][field],(dict,list)) or (not isinstance(req[key][field],type(v)) and not (v is None and req[key][field] is None)):
                            return self.reply({'error':f'Config invalid: {key}.{field}'},400)
                cfg={k:{key:req[k][key] for key in old[k]} for k in old}
                if not is_loopback_endpoint(cfg['model']['base_url']):return self.reply({'error':'For safety the dashboard only accepts localhost endpoints'},400)
                save_json(ROOT/'config.json',cfg);return self.reply({'ok':True})
            if p=='/api/start':
                with LOCK:
                    if CURRENT['proc'] and CURRENT['proc'].poll() is None:return self.reply({'error':'Another web run is active'},409)
                    suite=req.get('suite','smoke')
                    if suite not in ('smoke','standard'):return self.reply({'error':'Invalid suite'},400)
                    rid=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:5]
                    # Save output log outside run directory until created by Runner.
                    logdir=ROOT/'web'/'logs';logdir.mkdir(parents=True,exist_ok=True)
                    log=logdir/(rid+'.log')
                    f=open(log,'w',encoding='utf-8')
                    cmd=[sys.executable,str(ROOT/'bench.py'),'run','--suite',suite,'--run-id',rid]
                    if req.get('skip_agent') is True:cmd.append('--skip-agent')
                    if req.get('skip_judge') is True:cmd.append('--skip-judge')
                    proc=subprocess.Popen(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
                    f.close();CURRENT.update(proc=proc,run_id=rid,started=datetime.datetime.now().isoformat())
                    return self.reply({'run_id':rid,'ok':True})
            return self.reply({'error':'Unknown route'},404)
        except Exception as ex:return self.reply({'error':str(ex)},500)
    def log_message(self,fmt,*args):pass

def serve(port,host='0.0.0.0'):
    if not (1024<=port<=65535):raise ValueError('Port must be 1024..65535')
    server=ThreadingHTTPServer((host,port),Handler)
    print(f'LLM Bench UI: http://127.0.0.1:{port} (listening on {host}:{port}; trusted LAN only, no authentication)',flush=True)
    try:server.serve_forever()
    finally:server.server_close()
