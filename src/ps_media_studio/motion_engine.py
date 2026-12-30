import math, shutil, subprocess, uuid
from pathlib import Path
from motion_presets import PRESETS, choose

def render(image, output, duration, preset='Auto', prompt='', resolution=(1920,1080), fps=30):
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
        r=subprocess.run([exe,'-hide_banner','-loglevel','error','-nostdin','-i',str(image),'-vf',vf,'-frames:v',str(n),'-an','-c:v','libx264','-threads','4','-preset','fast','-crf','19','-movflags','+faststart',str(tmp)],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=3600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode: raise RuntimeError(r.stderr[-4000:])
        if not tmp.is_file() or tmp.stat().st_size == 0: raise RuntimeError("FFmpeg produced no video output.")
        if output.exists(): raise FileExistsError(output)
        tmp.rename(output)
    finally:
        tmp.unlink(missing_ok=True)
    return output
