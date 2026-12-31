"""Offline publishing metadata and chapter validation."""
import json, re, uuid
from pathlib import Path

def chapters(text):
    rows=[]
    for line in text.splitlines():
        if not line.strip(): continue
        m=re.fullmatch(r'\s*(\d+):(\d{2})(?::(\d{2}))?\s+(.+)',line)
        if not m: raise ValueError('Use MM:SS or HH:MM:SS followed by a chapter name')
        a,b,c,name=m.groups(); a,b=int(a),int(b)
        if b>=60 or (c is not None and int(c)>=60): raise ValueError('Invalid timestamp')
        t=a*60+b if c is None else a*3600+b*60+int(c)
        rows.append((t,name.strip()))
    if rows and (len(rows)<3 or rows[0][0]!=0 or any(b[0]-a[0]<10 for a,b in zip(rows,rows[1:]))): raise ValueError('Chapters need 00:00, at least three entries and 10 seconds between entries')
    return rows

def generate(title,language,channel,summary,keywords,credits):
    if not title.strip(): raise ValueError('Enter a song title')
    tags=list(dict.fromkeys(x.strip() for x in (keywords+','+language+' Christian song,Gospel music,'+channel).split(',') if x.strip()))
    return dict(title=(title+' | '+language+' Gospel Song | '+channel)[:100],description=f'{title}\n\n{summary}\n\nCredits:\n{credits}\n\nSubscribe to {channel} for more gospel music.',tags=', '.join(tags),hashtags=' '.join('#'+re.sub(r'[^\w]','',x) for x in tags[:3]),social=f'{title}\n{summary}\nWatch on {channel}.')

def save_package(folder,data):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    target=folder/('publishing_'+uuid.uuid4().hex[:8]); target.mkdir()
    (target/'metadata.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    (target/'youtube.txt').write_text('\n\n'.join(k.upper()+'\n'+str(v) for k,v in data.items() if k!='checklist'),encoding='utf-8')
    return target
