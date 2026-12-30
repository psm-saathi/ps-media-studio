import math, shutil, subprocess, uuid, json, tempfile, threading
from pathlib import Path
from motion_presets import PRESETS, choose

def render(image, output, duration, preset='Auto', prompt='', resolution=(1920,1080), fps=30, encoder="libx264", progress=None):
    exe=shutil.which('ffmpeg')
    if not exe: raise RuntimeError('FFmpeg not found on PATH. Restart VS Code after installation.')
    image, output=Path(image),Path(output)
    if not image.is_file(): raise FileNotFoundError(image)
    if output.exists(): raise FileExistsError(f'Output already exists: {output}')
    if not math.isfinite(duration) or not 0 < duration <= 600: raise ValueError('Duration must be 0–600 seconds.')
    if resolution not in ((1920,1080),(3840,2160)) or fps not in (24,25,30): raise ValueError('Invalid output settings')
    if preset not in PRESETS: raise ValueError('Unknown motion preset')
    if preset=='Auto': preset=choose(prompt)
    w,h=resolution; n=max(1,round(duration*fps)); t=f'on/{max(1,n-1)}'
    z={'Static':'1','Zoom in':f'1+0.12*{t}','Zoom out':f'1.12-0.12*{t}'}.get(preset,'1.12')
    x='(iw-iw/zoom)/2'; y='(ih-ih/zoom)/2'
    if preset=='Pan left': x=f'(iw-iw/zoom)*(1-{t})'
    if preset=='Pan right': x=f'(iw-iw/zoom)*{t}'
    if preset=='Pan up': y=f'(ih-ih/zoom)*(1-{t})'
    if preset=='Pan down': y=f'(ih-ih/zoom)*{t}'
    vf=f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},setsar=1,zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={w}x{h}:fps={fps},format=yuv420p"
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=output.with_name(f'.{uuid.uuid4().hex}.mp4')
    try:
        options={'libx264':['-preset','fast','-crf','19'], 'h264_nvenc':['-preset','p4','-cq','19'], 'h264_qsv':['-global_quality','19'], 'h264_amf':['-quality','balanced','-qp_i','19','-qp_p','19']}
        if encoder not in options: raise ValueError('Unknown encoder')
        cmd=[exe,'-hide_banner','-loglevel','error','-nostdin','-progress','pipe:1','-nostats','-i',str(image),'-vf',vf,'-frames:v',str(n),'-an','-c:v',encoder,'-threads','4',*options[encoder],'-movflags','+faststart',str(tmp)]
        with tempfile.TemporaryFile(mode='w+b') as err:
            with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=err,text=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
                timer=threading.Timer(3600,proc.kill); timer.start()
                try:
                    for line in proc.stdout:
                        if line.startswith('frame=') and progress:
                            try: progress(min(99,int(line.split('=',1)[1])*100//n))
                            except ValueError: pass
                    code=proc.wait()
                finally:
                    timer.cancel()
                    if proc.poll() is None: proc.kill(); proc.wait()
                if code:
                    err.seek(0); raise RuntimeError(err.read().decode('utf-8','replace')[-4000:] or f'FFmpeg exited {code}')
        validate_video(tmp,resolution,fps,n)
        if not tmp.is_file() or tmp.stat().st_size == 0: raise RuntimeError("FFmpeg produced no video output.")
        if output.exists(): raise FileExistsError(output)
        tmp.rename(output)
    finally:
        tmp.unlink(missing_ok=True)
    return output


def validate_video(path,resolution,fps,frames):
    exe=shutil.which('ffprobe')
    if not exe: raise RuntimeError('FFprobe not found on PATH')
    r=subprocess.run([exe,'-v','error','-select_streams','v:0','-show_entries','stream=width,height,avg_frame_rate,nb_frames,duration','-of','json',str(path)],capture_output=True,text=True,timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if r.returncode: raise RuntimeError(r.stderr)
    v=json.loads(r.stdout)['streams'][0]
    from fractions import Fraction
    if (v['width'],v['height'])!=tuple(resolution) or Fraction(v['avg_frame_rate'])!=fps or int(v['nb_frames'])!=frames or abs(float(v['duration'])-frames/fps)>1/fps: raise RuntimeError('Rendered video does not match requested settings')
