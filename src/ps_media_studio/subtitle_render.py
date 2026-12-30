"""Offline ASS/libass burn-in. Never modifies the source video."""
import json, math, os, re, shutil, subprocess, tempfile, threading
from pathlib import Path
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)

def stamp(cs):
    return f'{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}'

def colour(value, opacity=100):
    if not re.fullmatch(r'#[0-9a-fA-F]{6}',value): raise ValueError('Invalid colour')
    return f'&H{round(255*(1-opacity/100)):02X}{value[5:7]}{value[3:5]}{value[1:3]}&'

def safe(text):
    return str(text).replace('\\','＼').replace('{','｛').replace('}','｝').replace('\r','').replace('\n',r'\N')

def make_ass(rows,s):
    font=str(s['font']).replace(',',' ').replace('\n',' ').replace('\r',' ')
    opacity=s['opacity']; align={'Top':8,'Middle':5,'Bottom':2}[s['position']]
    primary=colour(s['color'],opacity); highlight=colour(s['highlight'],opacity)
    # libass karaoke uses secondary colour before highlighting, primary after.
    mode=s['karaoke']; fg=highlight if mode!='Off' else primary
    header='[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nScaledBorderAndShadow: yes\nWrapStyle: 0\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n'
    # ASS font size is based on line metrics, unlike Qt pixel size.
    # Calibrated approximation; exact metrics depend on the installed font.
    size=round(s['size']*1.30,2); trans_size=round(s['translation_size']*1.30,2)
    outline=colour(s['outline'],opacity)
    header+=f'Style: Main,{font},{size},{fg},{primary},{outline},{colour("#000000",opacity*160/255)},0,0,0,0,100,100,0,0,1,{s["stroke"]},{s["shadow"]},{align},80,80,80,1\n'
    if s['background']:
        clear=colour('#000000',0); bg=colour('#000000',s['background']*opacity/100)
        header+=f'Style: Box,{font},{size},{clear},{clear},{bg},{clear},0,0,0,0,100,100,0,0,3,4,0,{align},80,80,80,1\n'
    header+='\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'
    events=[]; last=0
    for r in rows:
        a,b=float(r['start']),float(r['end']); start,end=round(a*100),round(b*100)
        if not all(map(math.isfinite,(a,b))) or start<last or end<=start: raise ValueError('Invalid or overlapping subtitle timing')
        last=end; original=safe(r['text']); translation=safe(r.get('translation','')); duration=end-start
        if mode=='Whole line': original=r'{\k0}'+original
        elif mode=='Sweep': original=r'{\kf'+str(duration)+'}'+original
        elif mode=='Estimated words':
            words=original.split(); original=' '.join(r'{\k'+str(round((i+1)*duration/len(words))-round(i*duration/len(words)))+'}'+w for i,w in enumerate(words))
        trans=r'{\fs'+str(trans_size)+r'\1c'+('&H'+colour(s['translation_color'])[4:])+r'\2c'+('&H'+colour(s['translation_color'])[4:])+r'\1a&H'+f'{round(255*(1-opacity/100)):02X}'+r'&\2a&H'+f'{round(255*(1-opacity/100)):02X}'+r'&}'+translation
        if s['layout']=='Translation only': line=trans if translation else ''
        elif s['bilingual'] and translation:
            line=(trans+r'\N{\rMain}'+original) if s['layout']=='Translation first' else original+r'\N'+trans
        else: line=original
        if line:
            if s['background']:
                plain=safe(r['text']); tr=r'{\fs'+str(trans_size)+'}'+translation
                if s['layout']=='Translation only': box=tr
                elif s['bilingual'] and translation:
                    box=tr+r'\N{\rBox}'+plain if s['layout']=='Translation first' else plain+r'\N'+tr
                else: box=plain
                events.append(f'Dialogue: 0,{stamp(start)},{stamp(end)},Box,,0,0,0,,{box}')
            events.append(f'Dialogue: 1,{stamp(start)},{stamp(end)},Main,,0,0,0,,{line}')
    return header+'\n'.join(events)+'\n'

def probe(path):
    r=subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)],capture_output=True,encoding='utf-8',errors='replace',timeout=30,creationflags=FLAGS,check=True)
    return json.loads(r.stdout)

def render(source,dest,rows,style,duration,cancel,update):
    source,dest=Path(source).resolve(),Path(dest).resolve()
    if source==dest or dest.exists(): raise ValueError('Choose a new output filename')
    if dest.suffix.lower()!='.mp4': raise ValueError('Output must be MP4')
    info=probe(source); video=next((x for x in info['streams'] if x['codec_type']=='video' and not x.get('disposition',{}).get('attached_pic')),None); audio=next((x for x in info['streams'] if x['codec_type']=='audio'),None)
    if not video or not audio: raise ValueError('Select an assembled video with audio')
    length=float(info['format']['duration'])
    if abs(length-duration)>.25: raise ValueError('Video duration differs from the project audio; select the matching assembly')
    if not rows or rows[-1]['end']>length+.05: raise ValueError('Lyrics exceed video duration or are empty')
    with tempfile.TemporaryDirectory(prefix='.subtitle-',dir=dest.parent) as folder:
        folder=Path(folder); (folder/'lyrics.ass').write_text(make_ass(rows,style),encoding='utf-8'); staged=folder/'render.mp4'; log=folder/'progress.txt'
        with (folder/'errors.txt').open('w+b') as err:
            cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-i',str(source),'-map',f'0:{video["index"]}','-map',f'0:{audio["index"]}','-vf','ass=lyrics.ass:shaping=complex','-c:v','libx264','-preset','fast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart','-progress',str(log),str(staged)]
            p=subprocess.Popen(cmd,cwd=folder,stdout=subprocess.DEVNULL,stderr=err,creationflags=FLAGS)
            try:
                while p.poll() is None:
                    if cancel.wait(.25): raise InterruptedError('Export cancelled')
                    if log.exists():
                        times=re.findall(r'out_time_us=(\d+)',log.read_text(encoding='utf-8',errors='replace'))
                        if times:update(min(99,int(int(times[-1])/1e6/length*100)))
                if p.returncode: err.seek(0); raise RuntimeError(err.read().decode('utf-8','replace')[-3000:])
            finally:
                if p.poll() is None:p.kill();p.wait()
        result=probe(staged)
        if abs(float(result['format']['duration'])-length)>.25 or not {'video','audio'} <= {x['codec_type'] for x in result['streams']}: raise ValueError('Output validation failed')
        if cancel.is_set():raise InterruptedError('Export cancelled')
        if dest.exists():raise FileExistsError(dest)
        # Hard link publishes atomically without overwriting; same directory/volume.
        os.link(staged,dest)
    update(100)
