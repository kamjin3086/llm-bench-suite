def solve(d):
    seen=set();out=[]
    for x in d['events']:
        if x['id'] in seen:continue
        if not x['value']:continue # BUG falsy values lost
        seen.add(x['id']);out.append(x['value'])
    return out
