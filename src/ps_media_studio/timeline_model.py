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
