def solve(d):
    out=[]
    for a,b in sorted(d['ranges']):
        if not out or a>=out[-1][1]: out.append([a,b])
        else:out[-1][1]=max(out[-1][1],b)
    return out
