"""Pure-stdlib config, case data and local scoring utilities."""
from __future__ import annotations
import json, hashlib, html, re, os, sys, subprocess, shutil, time
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
CATEGORIES={'code':('编码与技术',30),'agent':('真实 Agent',25),'reasoning':('推理与决策',25),'instruction':('指令可靠性',7),'context':('长上下文',7),'chat':('聊天与表达',6)}

def load_json(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save_json(path,data):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');tmp.replace(p)

def read_config():
    for name in ('config.json','config.example.json'):
        p=ROOT/name
        if p.is_file():return load_json(p)
    raise FileNotFoundError('config.json missing; copy config.example.json to config.json first')
def cases():
    items=[json.loads(x) for x in (ROOT/'cases/quality-v1.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    assert len(items)==70 and len({x['id'] for x in items})==70
    return items

def fingerprint(data):return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
def safe_id(s):return bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}',s)) and '..' not in s

def parse_json_text(text):
    text=text.strip()
    if text.startswith('```'):
        text=re.sub(r'^```(?:json)?\s*','',text,flags=re.I);text=re.sub(r'\s*```\s*$','',text)
    try:return json.loads(text)
    except Exception:
        dec=json.JSONDecoder()
        for m in re.finditer(r'[\{\[]',text):
            try:
                x,end=dec.raw_decode(text[m.start():]);return x
            except Exception:pass
    raise ValueError('No parseable JSON object in model output')

def same(a,b):
    if isinstance(a,bool) or isinstance(b,bool):return type(a)==type(b) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):
        return abs(a-b)<0.00015
    if type(a)!=type(b):return False
    if isinstance(a,dict):return a.keys()==b.keys() and all(same(a[k],b[k]) for k in a)
    if isinstance(a,list):return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    return a==b

def extract_code(text,language):
    pat=r'```(?:'+('python|py' if language=='python' else 'javascript|js|typescript')+r')?\s*\n(.*?)```'
    parts=re.findall(pat,text,re.S|re.I)
    return (parts[0] if parts else text).strip()

# Both Python and Node grading execute generated model code. No network isolation: run only on trusted machine.
