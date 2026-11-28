def solve(d):
    seen=set(); balance=d['balance']
    for event in d['events']:
        if event['event_id'] in seen: continue
        amount=event['amount'] if event['action']=='credit' else -event['amount']
        if balance+amount<0: continue
        balance+=amount
        seen.add(event['event_id']) # BUG recorded too late
    return balance
