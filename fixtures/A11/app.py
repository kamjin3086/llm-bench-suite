def solve(d):
    result={}
    for line in d['rows'][1:]:
        parts=line.split(',')
        if len(parts)!=3:continue
        ident,amt,status=parts
        try:result[status]=result.get(status,0)+int(amt)
        except ValueError:pass
    return result
