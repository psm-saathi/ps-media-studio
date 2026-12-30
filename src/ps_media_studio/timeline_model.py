"""Non-destructive timing overrides, independent of storyboard image keys."""
import hashlib, json, math, os, tempfile
from pathlib import Path

MIN_DURATION = .05

def identity(root, audio):
    h=hashlib.sha256((Path(root)/'storyboard/storyboard.json').read_bytes())
    a=Path(audio); st=a.stat()
    h.update(str((a.name,st.st_size,st.st_mtime_ns)).encode())
    return h.hexdigest()

def apply(rows, ends):
    if len(rows)!=len(ends) or not rows: raise ValueError('Timing count mismatch')
    ends=[float(x) for x in ends]
    if abs(ends[-1]-rows[-1]['end'])>1e-6: raise ValueError('Audio end must stay fixed')
    start=0.; result=[]
    for row,end in zip(rows,ends):
        if not math.isfinite(end) or end-start<MIN_DURATION-1e-9: raise ValueError('Each scene must be at least 0.05 seconds')
        result.append(dict(row,start=start,end=end)); start=end
    return result

def load(root, token, rows):
    p=Path(root)/'storyboard/timeline_v1.json'
    if not p.exists(): return rows
    d=json.loads(p.read_text(encoding='utf-8'))
    if d.get('identity')!=token: raise ValueError('Saved timeline belongs to an older storyboard/audio. Reset timeline to use current source.')
    if d.get('scenes')!=[r['scene'] for r in rows]: raise ValueError('Saved scene order differs')
    return apply(rows,d['ends'])

def save(root, token, rows):
    p=Path(root)/'storyboard/timeline_v1.json'
    fd,name=tempfile.mkstemp(prefix='.timeline-',dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(dict(identity=token,scenes=[r['scene'] for r in rows],ends=[r['end'] for r in rows]),f,indent=2)
        os.replace(name,p)
    finally:
        Path(name).unlink(missing_ok=True)

# Version 2 stores edit instances separately from immutable source scenes.
import uuid

def instance_rows(rows):
    return [dict(r, instance=uuid.uuid4().hex, offset=0.) for r in rows]

def rebuild(rows, duration):
    if not rows: raise ValueError('Timeline must contain at least one clip')
    out=[]; start=0.; ids=set()
    for r in rows:
        d=float(r['end'])-float(r['start']); offset=float(r.get('offset',0))
        if not math.isfinite(d) or d<MIN_DURATION-1e-9 or not math.isfinite(offset) or offset<0: raise ValueError('Invalid clip duration or offset')
        uid=r['instance']
        if uid in ids: raise ValueError('Duplicate clip identity')
        ids.add(uid); out.append(dict(r,start=start,end=start+d)); start+=d
    if abs(start-duration)>1e-6: raise ValueError('Timeline must match audio duration')
    out[-1]['end']=duration
    return out

def operation(rows,i,action,at=None):
    if not 0<=i<len(rows): raise ValueError('Select a clip')
    a=[dict(r) for r in rows]; r=a[i]; duration=rows[-1]['end']; d=r['end']-r['start']
    if action in ('left','right'):
        j=i+(-1 if action=='left' else 1)
        if not 0<=j<len(a): raise ValueError('Already at timeline edge')
        a[i],a[j]=a[j],a[i]
    elif action in ('split','duplicate','insert'):
        cut=float(at) if action=='split' else r['start']+d/2
        if not r['start']+MIN_DURATION<=cut<=r['end']-MIN_DURATION: raise ValueError('Choose a split inside the clip')
        second=dict(r,instance=uuid.uuid4().hex,start=cut,offset=r.get('offset',0)+(cut-r['start']) if action=='split' else r.get('offset',0))
        if action=='insert': second.update(scene=0,section='Inserted placeholder',kind='Placeholder',path=None,offset=0.)
        second['transition']='cut'; r['end']=cut; a.insert(i+1,second)
    elif action=='delete':
        if len(a)==1: raise ValueError('Cannot delete the only clip')
        # Absorb removed time into adjacent clip, preserving audio length.
        if i: a[i-1]['end']+=d
        else: a[1]['start']-=d
        a.pop(i)
    elif action=='merge':
        if i+1>=len(a): raise ValueError('Select a clip before another clip')
        q=a[i+1]
        if r['scene']!=q['scene'] or abs(r.get('offset',0)+d-q.get('offset',0))>1e-6: raise ValueError('Merge requires contiguous pieces of the same source')
        r['end']+=q['end']-q['start']; a.pop(i+1)
    else: raise ValueError('Unknown edit')
    return rebuild(a,duration)

def load_edit(root,token,base):
    p=Path(root)/'storyboard/timeline_v2.json'
    if not p.exists(): return instance_rows(load(root,token,base))
    data=json.loads(p.read_text(encoding='utf-8'))
    if data.get('identity')!=token: raise ValueError('Saved timeline belongs to older source; reset timeline')
    sources={r['scene']:r for r in base}; rows=[]
    for r in data['clips']:
        n=r['scene']; source=sources[n] if n else dict(scene=0,section='Inserted placeholder',kind='Placeholder',path=None)
        rows.append(dict(source,instance=r['instance'],start=r['start'],end=r['end'],offset=r['offset'],transition=r.get('transition','cut'),transition_duration=r.get('transition_duration',.5)))
    return rebuild(rows,base[-1]['end'])

def save_edit(root,token,rows):
    p=Path(root)/'storyboard/timeline_v2.json'; fd,name=tempfile.mkstemp(prefix='.timeline-',dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(dict(identity=token,clips=[dict({k:r[k] for k in ('scene','instance','start','end','offset')},transition=r.get('transition','cut'),transition_duration=r.get('transition_duration',.5)) for r in rows]),f,indent=2)
        os.replace(name,p)
    finally: Path(name).unlink(missing_ok=True)
