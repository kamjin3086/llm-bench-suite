def solve(d):
    total=0; rejected=0
    for x in d['numbers']:
        if isinstance(x,int) and x>=0:
            total+=x
        else:
            rejected+=1
    return {'total':total,'rejected':rejected}
