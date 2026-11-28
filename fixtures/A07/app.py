def solve(d):
    cache={}; hits=0; outputs=[]
    for item in d['operations']:
        if item['op']=='set':cache[item['key']]=item.get('value')
        elif item['op']=='get':
            value=cache.get(item['key'])
            if value is not None:hits+=1
            outputs.append(value)
    return {'hits':hits,'outputs':outputs}
