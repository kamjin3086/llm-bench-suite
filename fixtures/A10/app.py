def solve(d):
    out={}
    for line in d['lines']:
        if not line or line.startswith('#'):continue
        parts=line.split(':')
        if len(parts)!=2:continue
        out[parts[0]]=parts[1]
    return out
