def solve(d):
    latest={}
    for e in d['events']:
        latest[e['id']]=e
    counts={};failed=[]
    for key,e in latest.items():
        status=e['status'];counts[status]=counts.get(status,0)+1
        if status=='failed':failed.append(key)
    return {'counts':counts,'failed':sorted(failed)}
