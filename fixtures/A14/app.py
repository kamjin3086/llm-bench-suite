def solve(d):
    probes=d['probes'];bad=[p['id'] for p in probes if not p['up']]
    status='healthy'
    if any(not p['up'] for p in probes):status='failed' # BUG ignores critical
    elif any(p['latency_ms']>d['threshold'] for p in probes):status='degraded'
    return {'status':status,'failing':sorted(bad)}
