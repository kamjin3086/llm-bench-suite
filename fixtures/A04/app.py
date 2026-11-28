def solve(d):
    nodes=d['nodes']; root=d['root']; result=[]; queue=[root]; seen=set()
    while queue:
        current=queue.pop(0)
        for n in nodes:
            if n['parent']==current:
                result.append(n['id']);queue.append(n['id'])
    return result
