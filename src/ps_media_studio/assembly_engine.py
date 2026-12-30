"""Offline storyboard assembly. All output is staged before publication."""
import hashlib, json, math, shutil, subprocess, tempfile, time
from pathlib import Path

TRANSITIONS={'cut':'Hard cut','fade':'Cross dissolve (held frame)','fadeblack':'Fade through black','fadewhite':'Fade through white','wipeleft':'Wipe left','wiperight':'Wipe right','slideleft':'Slide left','slideright':'Slide right','circleopen':'Circle reveal','zoomin':'Zoom in'}

FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def probe(p):
    r = subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(p)],capture_output=True,text=True, encoding='utf-8', errors='replace',timeout=30,creationflags=FLAGS)
    if r.returncode: raise ValueError(r.stderr or 'Cannot read media')
    return json.loads(r.stdout)

def plan(root, audio):
    root=Path(root); audio=Path(audio)
    if not all(shutil.which(x) for x in ('ffmpeg','ffprobe')): raise ValueError('FFmpeg and FFprobe required on PATH')
    a=probe(audio); duration=float(a['format']['duration'])
    if not math.isfinite(duration) or duration<=0 or not any(s['codec_type']=='audio' for s in a['streams']): raise ValueError('Invalid audio')
    scenes=read(root/'storyboard/storyboard.json')['scenes']
    mp=root/'images/image_manifest.json'; records=read(mp)['scenes'] if mp.exists() else {}
    hp=root/'videos/motion/motion_history.json'; history=read(hp) if hp.exists() else {}
    rows=[]; last=0; seen=set()
    for s in scenes:
        n=int(s['scene']); start=float(s['start']); end=float(s['end'])
        if n in seen or not all(map(math.isfinite,(start,end))) or abs(start-last)>.05 or end<=start: raise ValueError(f'Invalid or non-contiguous timing at scene {n}')
        seen.add(n); last=end
        key=hashlib.sha256(json.dumps(s,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        final=records.get(key,{}).get('final'); image=(root/final).resolve() if final else None
        if image and (not image.is_relative_to((root/'images').resolve()) or not image.is_file()): image=None
        entry=history.get(str(n),{}); name=entry.get('file',''); clip=root/'videos/motion'/Path(name).name
        # Existing history signatures cannot establish current scene identity or render settings.
        valid=False
        if image and name and clip.is_file() and clip.resolve().is_relative_to((root/'videos/motion').resolve()):
            try:
                v=next(x for x in probe(clip)['streams'] if x['codec_type']=='video'); valid=float(v['duration'])>0
            except (ValueError,KeyError,StopIteration,subprocess.SubprocessError): pass
        rows.append(dict(scene=n,start=start,end=end,section=s.get('section',''),kind='Motion' if valid else 'Image' if image else 'Placeholder',path=clip if valid else image))
    if not rows or abs(last-duration)>1: raise ValueError(f'Storyboard end {last:.3f}s differs from audio {duration:.3f}s; correct storyboard first')
    rows[-1]['end']=duration
    if rows[-1]['end']<=rows[-1]['start']: raise ValueError('Last scene is outside audio')
    return rows,duration

def assemble(rows,audio,output,resolution=(1920,1080),fps=30,final=False,progress=lambda n,msg:None,cancel=lambda:False):
    output=Path(output); audio=Path(audio); w,h=resolution
    if output.exists(): raise FileExistsError(output)
    if final and any(r['kind']!='Motion' for r in rows): raise ValueError('Final export requires all motion clips')
    output.parent.mkdir(parents=True,exist_ok=True)
    def run(args):
        with tempfile.TemporaryFile() as err:
            p=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y',*args],stderr=err,stdout=subprocess.DEVNULL,creationflags=FLAGS)
            deadline=time.monotonic()+3600
            try:
                while True:
                    if time.monotonic()>deadline: raise TimeoutError('FFmpeg export timed out')
                    if cancel(): raise InterruptedError('Export cancelled')
                    try: code=p.wait(timeout=.25); break
                    except subprocess.TimeoutExpired: pass
                if code: err.seek(0); raise RuntimeError(err.read().decode('utf-8','replace')[-3000:])
            finally:
                if p.poll() is None: p.kill(); p.wait()
    with tempfile.TemporaryDirectory(prefix='.assembly-',dir=output.parent) as td:
        td=Path(td); files=[]; prev=0; previous_frame=None
        for i,r in enumerate(rows):
            end=round(r['end']*fps); frames=end-prev; prev=end
            if frames<1: raise ValueError('Scene shorter than one frame')
            seconds=frames/fps; dest=td/f'{i:05}.mp4'
            progress(int(i*90/len(rows)),f"Scene {r['scene']}: {r['kind']}")
            vf=f'scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},tpad=stop_mode=clone:stop_duration={seconds},format=yuv420p'
            if r['kind']=='Placeholder':
                # Portable labelled slate generated without platform font paths.
                from PIL import Image, ImageDraw
                slate=td/'slate.png'; im=Image.new('RGB',(w,h),(28,36,48)); d=ImageDraw.Draw(im); d.text((w//2,h//2),f"MISSING SCENE {r['scene']:03}",fill='white',anchor='mm',font_size=max(24,w//30)); im.save(slate)
                inp=['-loop','1','-i',str(slate)]
            elif r['kind']=='Image': inp=['-loop','1','-i',str(r['path'])]
            else:
                offset=float(r.get('offset',0))
                if offset:
                    stream=next(x for x in probe(r['path'])['streams'] if x['codec_type']=='video')
                    offset=min(offset,max(0.,float(stream['duration'])-1/max(1,fps)))
                inp=['-ss',str(offset),'-i',str(r['path'])]
            run([*inp,'-vf',vf,'-frames:v',str(frames),'-an','-c:v','libx264','-preset','fast','-crf','19','-threads','4',str(dest)])
            effect=r.get('transition','cut')
            if effect not in TRANSITIONS: raise ValueError('Unknown transition: '+str(effect))
            length=float(r.get('transition_duration',.5))
            if not math.isfinite(length) or not .1<=length<=3: raise ValueError('Transition duration must be 0.1 to 3 seconds')
            count=min(frames-1,round(length*fps))
            if effect!='cut' and previous_frame is not None and count>=2:
                mixed=td/f'mix{i:05}.mp4'; d=count/fps
                progress(int(i*90/len(rows)),f"Transition {i+1}: {TRANSITIONS[effect]}")
                graph=f'[0:v]format=yuv444p,settb=1/{fps},setpts=PTS-STARTPTS,fps={fps}[a];[1:v]format=yuv444p,settb=1/{fps},setpts=PTS-STARTPTS,fps={fps}[b];[a][b]xfade=transition={effect}:duration={d:.9f}:offset=0,format=yuv420p[v]'
                run(['-filter_complex_threads','1','-loop','1','-framerate',str(fps),'-t',str(d+2/fps),'-i',str(previous_frame),'-i',str(dest),'-filter_complex',graph,'-map','[v]','-frames:v',str(frames),'-an','-c:v','libx264','-preset','fast','-crf','19','-threads','4',str(mixed)])
                mixed.replace(dest)
            files.append(dest.name)
            if i+1<len(rows) and rows[i+1].get('transition','cut')!='cut':
                previous_frame=td/f'last{i:05}.png'
                run(['-ss',str(max(0,(frames-1)/fps-.000001)),'-i',str(dest),'-frames:v','1','-threads','1',str(previous_frame)])
                if not previous_frame.exists(): raise ValueError('Could not extract transition frame')
            else: previous_frame=None
        manifest=td/'concat.txt'; manifest.write_text(''.join(f"file '{f}'\n" for f in files),encoding='utf-8')
        staged=td/'assembled.mp4'; progress(92,'Combining clips and original audio')
        run(['-f','concat','-safe','1','-i',str(manifest),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',str(staged)])
        info=probe(staged); v=next(s for s in info['streams'] if s['codec_type']=='video'); a=next(s for s in info['streams'] if s['codec_type']=='audio')
        if (v['width'],v['height'])!=(w,h) or abs(float(v['duration'])-rows[-1]['end'])>2/fps or abs(float(a['duration'])-rows[-1]['end'])>.15: raise ValueError('Export duration or resolution validation failed')
        if cancel(): raise InterruptedError('Export cancelled')
        if output.exists(): raise FileExistsError(output)
        staged.rename(output)
    progress(100,'Saved'); return output
