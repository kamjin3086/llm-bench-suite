"""OpenAI-compatible inference client (stdlib only)."""
from __future__ import annotations
import urllib.request,urllib.error,json,time

def request_json(url,method='GET',body=None,api_key='none',timeout=30):
    data=json.dumps(body,ensure_ascii=False).encode() if body is not None else None
    headers={'Accept':'application/json','Content-Type':'application/json'}
    if api_key:headers['Authorization']='Bearer '+api_key
    req=urllib.request.Request(url,data=data,headers=headers,method=method)
    try:
        with urllib.request.urlopen(req,timeout=timeout) as res:return json.load(res)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'HTTP {e.code}: {e.read(1200).decode(errors="replace")}') from e

def models(config):
    m=config['model'];ans=request_json(m['base_url'].rstrip('/')+'/models',api_key=m.get('api_key','none'),timeout=10)
    return [v['id'] for v in ans.get('data',[]) if 'id' in v]

def model_id(config):
    id=config['model']['id'].strip()
    if id and id!='auto':return id
    avail=models(config)
    if len(avail)!=1:raise ValueError(f'config model.id is auto, but server listed {len(avail)} models: {avail}. Specify a concrete ID.')
    return avail[0]

def call(config,mid,case):
    m=config['model'];g=config['generation']
    body={'model':mid,'messages':[{'role':'system','content':case.get('system','Answer directly.')},{'role':'user','content':case['prompt']}], 'max_completion_tokens':g['max_completion_tokens'], 'stream':False}
    if g.get('sampling_policy')!='server-defaults':body['temperature']=g['temperature']
    if g.get('reasoning_effort') and g['reasoning_effort']!='default':body['reasoning_effort']=g['reasoning_effort']
    if g.get('seed') is not None:body['seed']=g['seed']
    start=time.monotonic()
    resp=request_json(m['base_url'].rstrip('/')+'/chat/completions','POST',body,m.get('api_key','none'),g.get('timeout_seconds',240))
    elapsed=time.monotonic()-start
    msg=resp['choices'][0]['message'];content=msg.get('content') or ''
    if isinstance(content,list):content='\n'.join(str(it.get('text','')) for it in content if isinstance(it,dict))
    if not isinstance(content,str):content=str(content)
    return {'text':content,'elapsed_s':round(elapsed,3),'usage':resp.get('usage',{}),'timings':resp.get('timings',{}),'finish_reason':resp.get('choices',[{}])[0].get('finish_reason'),'reasoning_chars':len(msg.get('reasoning_content') or '')}
