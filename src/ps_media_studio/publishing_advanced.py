"""Phase 6.3: local profiles, chapter generation, thumbnail and batch delivery."""
import json, uuid, math
from pathlib import Path
from publishing_engine import chapters

def timeline_chapters(rows):
    groups=[]
    for r in rows:
        t=float(r['start']); name=str(r['section']).strip()
        if not math.isfinite(t) or t<0 or not name: raise ValueError('Invalid timeline row')
        if not groups or name!=groups[-1][1]: groups.append((int(t),name))
    if not groups or groups[0][0]!=0: raise ValueError('Timeline must start at zero')
    end=float(rows[-1]['end']); selected=[]
    for t,name in groups:
        if end-t>=10 and (not selected or t-selected[-1][0]>=10): selected.append((t,name))
    result='\n'.join(f'{t//60:02d}:{t%60:02d} {n}' for t,n in selected)
    if not result: raise ValueError('No eligible chapters')
    chapters(result); return result

def write_profile(path,data):
    with Path(path).open('x',encoding='utf-8') as f: json.dump(data,f,ensure_ascii=False,indent=2)

def history(folder):
    return sorted(Path(folder).glob('publishing_*/metadata.json'),key=lambda p:p.stat().st_mtime,reverse=True)
