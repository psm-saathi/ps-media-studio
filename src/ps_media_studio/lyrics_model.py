"""Independent Unicode lyric timing and SRT export."""
import json, math, re, hashlib
from pathlib import Path

def audio_id(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def lines(text):
    return [s.strip() for s in text.splitlines() if s.strip() and not re.fullmatch(r'\s*\[.*\]\s*|\s*\(.*\)\s*',s)]

def estimate(text,duration):
    items=lines(text)
    return [dict(start=duration*i/len(items),end=duration*(i+1)/len(items),text=s,translation='') for i,s in enumerate(items)]

def validate(rows,duration):
    if not rows: raise ValueError('No lyrics to save or export')
    last=0
    for i,r in enumerate(rows,1):
        a,b=r['start'],r['end']
        if not all(map(math.isfinite,(a,b))) or a<0 or b>duration+.000001 or round(b*1000)<=round(a*1000) or a<last-.000001 or not r['text'].strip(): raise ValueError(f'Invalid timing, overlap or empty text at line {i}')
        last=b
    return rows

def save(path,rows,duration,identity):
    validate(rows,duration); path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(dict(version=1,audio_sha256=identity,rows=rows),ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(path)

def stamp(t):
    ms=round(t*1000); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'

def srt(rows,duration):
    validate(rows,duration)
    return '\n\n'.join(f"{i}\n{stamp(r['start'])} --> {stamp(r['end'])}\n{r['text'].strip()}"+ ('\n'+r['translation'].strip() if r.get('translation','').strip() else '') for i,r in enumerate(rows,1))+'\n'
