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
        if not all(map(math.isfinite,(a,b))): raise ValueError(f'Line {i}: timing must be finite')
        if a<0 or b>round(duration,3)+.000001: raise ValueError(f'Line {i}: outside audio duration')
        if round(b*1000)<=round(a*1000): raise ValueError(f'Line {i}: end must follow start')
        if a<last-.000001: raise ValueError(f'Line {i}: overlaps previous line')
        if not r['text'].strip(): raise ValueError(f'Line {i}: empty lyric text')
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


def parse_srt(data):
    def seconds(s):
        h,m,sec,ms=map(int,re.split('[:,.]',s)); return h*3600+m*60+sec+ms/1000
    rows=[]
    for block in re.split(r'\n\s*\n',data.strip().replace('\r','')):
        parts=block.splitlines(); idx=1 if parts[0].strip().isdigit() else 0
        match=re.fullmatch(r'(\d+:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d+:\d{2}:\d{2}[,.]\d{3})',parts[idx].strip())
        if not match: raise ValueError('Invalid SRT timestamp')
        rows.append(dict(start=seconds(match[1]),end=seconds(match[2]),text='\n'.join(parts[idx+1:]),translation=''))
    return rows

def parse_lrc(data,duration):
    items=[]
    for line in data.splitlines():
        matches=list(re.finditer(r'\[(\d+):(\d{2}(?:\.\d+)?)\]',line))
        if matches:
            text=line[matches[-1].end():].strip()
            if text:
                items.extend((int(m[1])*60+float(m[2]),text) for m in matches)
    items.sort()
    return [dict(start=t,end=items[i+1][0] if i+1<len(items) else duration,text=text,translation='') for i,(t,text) in enumerate(items)]

def lrc(rows,duration):
    validate(rows,duration)
    return '\n'.join(f"[{int(r['start']//60):02}:{r['start']%60:06.3f}]"+r['text'].replace('\n',' ') for r in rows)+'\n'
