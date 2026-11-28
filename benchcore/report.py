"""Self-contained offline HTML report; no JS dependencies or database."""
from __future__ import annotations
from pathlib import Path
import json,html,statistics,datetime,collections,math
from .base import ROOT,CATEGORIES,load_json,save_json,cases

def e(x):return html.escape(str(x),quote=True)
def percent(x):return f'{x:.1f}' if isinstance(x,(int,float)) else '—'
def bar(v):return f'<div class="bar"><span style="width:{max(0,min(100,v or 0))}%"></span></div>'
def tag(text,kind='muted'):return f'<span class="badge {kind}">{e(text)}</span>'
def build_report(directory):
    directory=Path(directory)
    if not (directory/'manifest.json').exists():return
    manifest=load_json(directory/'manifest.json');lookup={x['id']:x for x in cases()}
    entries=[]
    for cid in manifest['case_ids']:
        p=directory/'responses'/(cid+'.json')
        entries.append((lookup[cid],load_json(p) if p.exists() else {'id':cid,'status':'not_started'}))
    complete=[r['score'] for _,r in entries if r['status']=='scored' and isinstance(r.get('score'),(int,float))]
    pending=[r for _,r in entries if r['status']!='scored']
    done=not pending
    cat=[];scoreweighted=0
    for key,(label,weight) in CATEGORIES.items():
        rows=[r for c,r in entries if c['category']==key]
        val=[r['score'] for r in rows if r['status']=='scored' and isinstance(r.get('score'),(float,int))]
        avg=statistics.mean(val) if val else None
        cat.append((key,label,weight,len(val),len(rows),avg))
        if avg is not None:scoreweighted+=avg*weight/100
    final_score=round(scoreweighted,2) if done and len(entries)==70 and set(manifest['case_ids'])=={x['id'] for x in cases()} else None
    errors=sum(r['status']=='error' for c,r in entries)
    m=dict(manifest,summary={'overall':final_score,'scored':len(complete),'total':len(entries),'pending':len(pending),'errors':errors,'categories':{key:{'score':avg,'scored':k,'total':n,'weight':weight} for key,_,weight,k,n,avg in cat}})
    save_json(directory/'results.json',m)
    conf=manifest['config'];start=manifest['started_at'];mid=manifest['model_id']
    cat_html=''.join(f'''<div class="category"><div class="cathead"><b>{e(label)}</b><span>{percent(avg)} <small>/ 100　 ·　{k}/{n} 题　 ·　权重 {weight}%</small></span></div>{bar(avg)}</div>''' for _,label,weight,k,n,avg in cat)
    detail=[]
    for case,r in entries:
        status=r['status'];cl='pass' if status=='scored' and (r.get('score') or 0)>=75 else 'fail' if status=='scored' else 'pending'
        if status=='error':cl='fail'
        scored=f'{r["score"]:.1f}' if isinstance(r.get('score'),(int,float)) else '—'
        response=r.get('response',{});answer=response.get('text','');grade=r.get('grade',{});judge=r.get('judge',{})
        scorebits=f'<div class="scoreinfo">得分 {scored}/100　 ·　{e(status)}　 ·　{e(case["difficulty"])}　 ·　{e(case["language"])}　 ·　{e(case["scope"])}</div>'
        details=f'<div class="content"><div class="subhead">题目</div><pre>{e(case["prompt"])}</pre>'
        if answer:details+=f'<div class="subhead">模型回答</div><pre>{e(answer[:28000])}</pre>'
        if case['kind'].startswith('agent'):
            details+='<div class="subhead">Agent 执行</div>'
            details+=f'<p>工具调用次数：{e(response.get("tool_calls",0))} · 用时：{e(response.get("elapsed_s","—"))}s · <span class="notice">提示：工作目录隔离 ≠ 安全沙箱</span></p>'
        if response.get('usage'):
            u=response['usage'];details+=f'<p class="muted">Token: {e(json.dumps(u,ensure_ascii=False))}　耗时 {e(response.get("elapsed_s","—"))}s</p>'
        if grade:
            details+='<div class="subhead">客观评分</div>'
            details+=f'<p>{e(grade.get("kind",""))} · {e(grade.get("score","—"))}分</p>'
            if grade.get('penalties'):details+=f'<p class="notice">约束扣分：{e(", ".join(grade["penalties"]))}</p>'
            if 'checks' in grade:
                checks=grade['checks'];passed=sum(x.get('passed') is True for x in checks)
                details+=f'<p>测试通过 {passed}/{len(checks)}</p>'
                for i,x in enumerate(checks[:12],1):
                    details+=f'<div class="check"><b>{"✓" if x.get("passed") else "✕"} Check {i}</b> <code>expected={e(json.dumps(x.get("expected"),ensure_ascii=False))}</code> <code>actual={e(json.dumps(x.get("actual"),ensure_ascii=False))}</code> {e(x.get("error",""))}</div>'
            if grade.get('error'):details+=f'<p class="notice">{e(grade["error"])}</p>'
        if judge:
            details+=f'<div class="subhead">云端裁判</div><p>{e(judge.get("reason",""))}</p>'
            details+=f'<p class="muted">{e(json.dumps(judge.get("scores",{}),ensure_ascii=False))} · {e(judge.get("model",""))}</p>'
        if r.get('error'):details+=f'<p class="notice">执行错误：{e(r["error"])}</p>'
        details+='</div>'
        detail.append(f'''<details class="case" data-state="{cl}" data-category="{e(case['category'])}" data-key="{e(case['id']+' '+case['title'])}">
        <summary><span class="dot {cl}"></span><span class="case-title">{e(case['id'])} · {e(case['title'])}</span>{tag(CATEGORIES[case['category']][0])}<strong>{scored}</strong></summary>{scorebits}{details}</details>''')
    if final_score is None:
        hero='未完成'
        overall_note='仅完整 70 题且全部成功评分才计算综合分；抽样、待裁判或出错时不计算。'
    else:hero=f'{final_score:.1f}';overall_note='本次题目全部完成，分类权重加权后的综合分。'
    template='''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LLM Bench · REPORT_ID</title><style>
:root{color-scheme:dark;--bg:#0a1019;--panel:#121b29;--line:#263447;--text:#e6edf7;--muted:#9aaabd;--blue:#65b6ff;--green:#5cdca7;--red:#ff8490;--amber:#ffd28b}*{box-sizing:border-box}body{font-family:Inter,ui-sans-serif,-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:var(--bg);color:var(--text);margin:0;line-height:1.6}a{color:var(--blue)}.wrap{max-width:1200px;margin:auto;padding:40px 24px 90px}.eyebrow{letter-spacing:.17em;text-transform:uppercase;color:#76aede;font-size:12px;font-weight:700}h1{font-size:38px;line-height:1.2;margin:8px 0 10px;letter-spacing:-1.1px}h2{font-size:22px;margin:0 0 18px}.intro{color:var(--muted);margin:0 0 28px}.grid{display:grid;grid-template-columns:1.2fr repeat(3,1fr);gap:14px;margin:22px 0 30px}.panel,.metric{border:1px solid var(--line);border-radius:15px;background:var(--panel);padding:22px}.hero{font-size:48px;font-weight:750;color:#91ccff;line-height:1.2;letter-spacing:-2px}.metric .num{font-size:30px;font-weight:700;line-height:1.5}.cap{color:var(--muted);font-size:13px}.two{display:grid;grid-template-columns:1.3fr .8fr;gap:18px;margin-bottom:26px}.category{margin:17px 0}.cathead{display:flex;justify-content:space-between;gap:10px;font-size:14px}.cathead small{color:var(--muted)}.bar{height:9px;background:#28384a;border-radius:999px;overflow:hidden;margin-top:7px}.bar span{display:block;height:100%;background:linear-gradient(90deg,#357bb9,#72d6d1);border-radius:999px}.info{font-size:14px;line-height:2;color:var(--muted);overflow-wrap:anywhere}.info b{color:var(--text)}.filter{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:18px 0}.filter button,.filter select,.filter input{background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:10px 13px;color:var(--text);font:inherit}.filter button{cursor:pointer}.filter button.active{border-color:#65b6ff;color:#90cdff}.filter input{flex:1;min-width:210px}.case{border:1px solid var(--line);border-radius:11px;background:var(--panel);margin:9px 0;overflow:hidden}.case>summary{list-style:none;display:flex;gap:12px;align-items:center;padding:16px;cursor:pointer}.case>summary::-webkit-details-marker{display:none}.case>summary strong{margin-left:auto;font-size:16px}.case-title{flex:1;font-weight:600}.dot{width:9px;height:9px;border-radius:50%;background:var(--amber);flex-shrink:0}.dot.pass{background:var(--green)}.dot.fail{background:var(--red)}.badge{font-size:11px;color:#a3c6e9;border:1px solid #35536d;border-radius:999px;padding:2px 9px;white-space:nowrap}.scoreinfo{color:var(--muted);font-size:12px;padding:0 16px 14px}.content{border-top:1px solid var(--line);padding:18px}.subhead{font-size:13px;color:#8cbff1;font-weight:700;margin:12px 0 8px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.7 ui-monospace,SFMono-Regular,Consolas,monospace;background:#0b1522;border:1px solid #263448;border-radius:10px;padding:14px;max-height:520px;overflow:auto}code{font-size:12px;overflow-wrap:anywhere}.check{font-size:12px;color:#a8b8cb;border-bottom:1px solid #263448;padding:5px 0}.check code{display:block;white-space:pre-wrap}.muted{color:var(--muted)}.notice{color:var(--amber)}footer{color:var(--muted);font-size:12px;padding:35px 0 0}@media(max-width:850px){.grid{grid-template-columns:repeat(2,1fr)}.two{grid-template-columns:1fr}.wrap{padding:23px 14px}h1{font-size:29px}.case>summary{flex-wrap:wrap}}
</style></head><body><main class="wrap"><div class="eyebrow">Local LLM Bench · Quality Suite v1.0</div><h1>模型质量评测报告</h1><p class="intro">MODEL_LABEL　 ·　 MODEL_ID　 ·　 RUN_START</p><section class="grid"><div class="metric"><div class="cap">综合质量分 / 100</div><div class="hero">HERO</div><div class="cap">OVERALL_NOTE</div></div><div class="metric"><div class="cap">已评分题目</div><div class="num">SCORED</div><div class="cap">共 TOTAL 题</div></div><div class="metric"><div class="cap">待完成/待评分</div><div class="num">PENDING</div><div class="cap">缺失分数不会计 0</div></div><div class="metric"><div class="cap">环境或执行错误</div><div class="num">ERRORS</div><div class="cap">单独记录，不伪装模型失败</div></div></section><section class="two"><div class="panel"><h2>能力分布</h2>CAT_HTML</div><div class="panel"><h2>评测信息</h2><div class="info"><b>运行 ID</b><br>RUN_ID<br><b>题库 SHA-256</b><br>SUITE_HASH<br><b>参数快照</b><pre>CONFIG</pre><b>报告生成</b><br>GENERATED</div></div></section><section><h2>逐题结果 <span class="cap">可展开题目、原始回答、测试证据与裁判理由</span></h2><div class="filter"><button class="active" data-filter="all">全部</button><button data-filter="pass">达标 ≥75</button><button data-filter="fail">未达标 / 错误</button><button data-filter="pending">待评分</button><select id="category"><option value="all">全部分类</option>CATEGORY_OPTIONS</select><input id="find" placeholder="搜索题号 / 题目标题"></div>DETAIL_HTML</section><footer>LLM Bench Quality v1 · 这是可离线阅读的静态报告。客观测试使用预设测试用例；云端开放题评分会受裁判模型影响。隔离工作目录不等于安全沙箱。</footer></main><script>
const buttons=document.querySelectorAll('[data-filter]');let state='all';const sel=document.getElementById('category'),input=document.getElementById('find');function update(){const key=input.value.trim().toLowerCase();document.querySelectorAll('.case').forEach(el=>{const fits=state==='all'||el.dataset.state===state;el.style.display=(fits&&(sel.value==='all'||el.dataset.category===sel.value)&&el.dataset.key.toLowerCase().includes(key))?'':'none';});}buttons.forEach(el=>el.addEventListener('click',()=>{buttons.forEach(x=>x.classList.remove('active'));el.classList.add('active');state=el.dataset.filter;update();}));sel.addEventListener('change',update);input.addEventListener('input',update);
</script></body></html>'''
    replacements={
       'REPORT_ID':e(manifest['run_id']),'MODEL_LABEL':e(manifest['label']),'MODEL_ID':e(mid),'RUN_START':e(start),'HERO':hero,
       'OVERALL_NOTE':e(overall_note),'SCORED':str(len(complete)),'TOTAL':str(len(entries)),'PENDING':str(len(pending)),'ERRORS':str(errors),
       'CAT_HTML':cat_html,'RUN_ID':e(manifest['run_id']),'SUITE_HASH':e(manifest.get('suite_sha256','')[:24]),'CONFIG':e(json.dumps(conf,ensure_ascii=False,indent=2)),
       'GENERATED':e(datetime.datetime.now().astimezone().isoformat(timespec='seconds')),
       'CATEGORY_OPTIONS':''.join(f'<option value="{key}">{e(label)}</option>' for key,(label,_) in CATEGORIES.items()),
       'DETAIL_HTML':'\n'.join(detail)
    }
    for a,b in replacements.items():template=template.replace(a,b)
    (directory/'report.html').write_text(template,encoding='utf-8')
    return directory/'report.html'
