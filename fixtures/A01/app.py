def solve(d):
    items=sorted(d['items'],key=lambda x:(x['ts'],x['id']))
    cursor=d.get('cursor')
    start=0
    if cursor is not None:
        for i,x in enumerate(items):
            if x['id']==cursor:
                start=i # BUG: must skip cursor
                break
    return [x['id'] for x in items[start:start+d['limit']]]
