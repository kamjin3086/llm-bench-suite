def solve(d):
    result=[]
    for x in d['records']:
        name=x['name'].lower()
        if name not in result:result.append(name)
    return sorted(result)
