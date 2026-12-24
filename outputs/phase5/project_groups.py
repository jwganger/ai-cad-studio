"""Group saved video attempts by explicit parent links, never by name or capture."""
import json

def group_jobs(jobs):
    by_id={j['id']:j for j in jobs}
    requests={k:json.loads(j['request']) for k,j in by_id.items()}
    resolved={}
    def root(key):
        path=[]
        positions={}
        while key not in resolved:
            if key in positions:
                key=min(path[positions[key]:])
                break
            positions[key]=len(path)
            path.append(key)
            parent=requests[key].get('parent_job')
            if parent not in by_id:break
            key=parent
        result=resolved.get(key,key)
        for member in path:resolved[member]=result
        return result
    groups={}
    for job in sorted(jobs,key=lambda j:(j['created'],j['id']),reverse=True):
        groups.setdefault(root(job['id']),[]).append(job)
    return groups

def collapse_projects(projects,jobs):
    lookup={p['id']:p for p in projects}; replacement={};hidden=set()
    for root,attempts in group_jobs(jobs).items():
        members=[]
        for j in attempts:
            if j['status']!='ready' or not j.get('result'):continue
            result=json.loads(j['result']);p=lookup.get(result.get('project'))
            if p:members.append((j,p))
        if not members:continue
        latest=dict(members[0][1]);ids={p['id'] for _,p in members}
        latest['id']=members[-1][1]['id']
        latest['pending']=sum(lookup[i]['pending'] for i in ids)
        latest['status']='Review needed' if latest['pending'] else 'Saved project'
        latest['detail']=str(len(members))+' saved attempts · earlier designs in project history'
        latest['attempts']=[{'job':j['id'],'project':p['id'],'name':p['name'],'created':j['created'],'href':p['href']} for j,p in members]
        replacement[members[0][1]['id']]=latest;hidden.update(ids-{members[0][1]['id']})
    return [replacement.get(p['id'],p) for p in projects if p['id'] not in hidden]
