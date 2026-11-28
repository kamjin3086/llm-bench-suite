def solve(data):
    states={}
    for event in data['events']:
        states[event['id']]=event['ok']  # BUG last failure overwrites success
    return {'successful':sorted(k for k,v in states.items() if v),'failed':sorted(k for k,v in states.items() if not v)}
