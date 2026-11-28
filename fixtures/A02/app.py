def solve(d):
    item=d['entries'].get(d['key'])
    if item is None: return None
    if item['expires_at'] < d['now']: return None  # BUG boundary
    return item['value']
