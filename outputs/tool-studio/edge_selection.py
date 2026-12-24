"""Exact sampled-geometry compatibility for immutable legacy edge views."""
def sample_key(edge):
    points=tuple(tuple(p) for p in edge['points'])
    return edge.get('body'),min(points,tuple(reversed(points)))


def recover_chains(saved,rebuilt):
    old={};new={}
    for edge in saved:old.setdefault(sample_key(edge),[]).append(edge)
    for edge in rebuilt:new.setdefault(sample_key(edge),[]).append(edge)
    translations={};matches={}
    for key,rows in old.items():
        candidates=new.get(key,[])
        if len(rows)==len(candidates)==1:
            source=candidates[0];target=rows[0]
            translations[(source.get('body'),source['id'])]=target['id'];matches[(target.get('body'),target['id'])]=source
    for edge in saved:
        source=matches.get((edge.get('body'),edge['id']))
        if source:
            chain=[translations.get((source.get('body'),key)) for key in source.get('tangent_chain_ids',[source['id']])]
            if all(key is not None for key in chain):edge['tangent_chain_ids']=chain


def resolve_ids(keys,descriptors,available):
    result=[]
    for key in keys:
        if key in available:result.append(key);continue
        points=descriptors.get(key) if isinstance(descriptors,dict) else None
        if not isinstance(points,list):raise ValueError('Selected edges changed. Reselect edges on the current body.')
        signature=sample_key({'points':points})
        matches=[ident for ident,(_,row) in available.items() if sample_key(row)==signature]
        if len(matches)!=1:raise ValueError('Selected edge is changed or ambiguous. Reselect it on the current body.')
        result.append(matches[0])
    return result
