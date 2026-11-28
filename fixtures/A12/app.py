def solve(d):
    cfg=d['defaults'].copy()
    cfg.update(d['config'])
    cfg.update(d['cli'])
    return cfg
