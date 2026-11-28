def solve(d):
    result=d['defaults'].copy()
    for layer in (d['env'],d['flags']):
        for k,v in layer.items():
            if v: result[k]=v  # BUG truthiness
    return result
