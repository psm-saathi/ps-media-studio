"""Offline delivery encoding of an already assembled music video."""
import json, subprocess, time, uuid
from pathlib import Path

PRESETS={'YouTube Full HD':(1920,1080,12),'YouTube 4K':(3840,2160,40),'Facebook HD':(1280,720,6),'Shorts / Reels':(1080,1920,10),'Custom':(1920,1080,12)}
ENCODERS={'CPU H.264':'libx264','NVIDIA H.264':'h264_nvenc','Intel H.264':'h264_qsv','AMD H.264':'h264_amf'}
def probe(path):
    r=subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)],capture_output=True,check=True)
    return json.loads(r.stdout)
def encode(source,output,width,height,fps,bitrate,audio_rate,encoder,logo=None,cancel=lambda:False,progress=lambda n:None):
    source,output=Path(source).resolve(),Path(output).resolve()
    if not source.is_file() or output.exists() or source==output: raise ValueError('Choose an existing source and a new output file')
    if width%2 or height%2 or min(width,height)<64 or max(width,height)>4096: raise ValueError('Use even dimensions from 64 to 4096')
    if encoder not in ENCODERS.values() or not 1<=bitrate<=100 or fps not in (24,25,30,50,60) or audio_rate not in (128,192,256,320): raise ValueError('Invalid encoding settings')
    info=probe(source); duration=float(info['format']['duration'])
    if not any(s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic') for s in info['streams']) or not any(s['codec_type']=='audio' for s in info['streams']): raise ValueError('Source must contain video and audio')
    output.parent.mkdir(parents=True,exist_ok=True); temp=output.with_name('.'+uuid.uuid4().hex+'.mp4'); log=temp.with_suffix('.log')
    base=f'scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1'
    cmd=['ffmpeg','-nostdin','-hide_banner','-y','-i',str(source)]
    if logo:
        cmd+=['-i',str(logo),'-filter_complex',f'[0:v:0]{base}[v];[1:v:0]scale={max(32,width//8)}:-1[logo];[v][logo]overlay=W-w-24:24[out]','-map','[out]']
    else: cmd+=['-vf',base,'-map','0:v:0']
    cmd+=['-map','0:a:0','-c:v',encoder,'-pix_fmt','yuv420p','-r',str(fps),'-b:v',f'{bitrate}M','-c:a','aac','-b:a',f'{audio_rate}k','-movflags','+faststart','-progress','pipe:1','-nostats',str(temp)]
    import threading, queue
    q=queue.Queue(); p=None
    try:
        with log.open('wb') as err:
            p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=err)
            def reader():
                for line in p.stdout: q.put(line)
            t=threading.Thread(target=reader,daemon=True); t.start()
            while p.poll() is None:
                if cancel(): raise InterruptedError('Export cancelled')
                try:
                    line=q.get(timeout=.1).decode('ascii','replace').strip()
                    if line.startswith('out_time_us='): progress(min(99,max(0,int(int(line.split('=')[1])/1e6/duration*100))))
                except (queue.Empty,ValueError): pass
            t.join()
        if p.returncode: raise RuntimeError(log.read_text(encoding='utf-8',errors='replace')[-2500:])
        if cancel(): raise InterruptedError('Export cancelled')
        result=probe(temp)
        if abs(float(result['format']['duration'])-duration)>.5: raise ValueError('Output duration differs from source')
        # Exclusive publication prevents overwriting an existing output.
        import os
        os.link(temp,output)
        progress(100); return output
    finally:
        if p and p.poll() is None:
            p.terminate()
            try: p.wait(timeout=3)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
        temp.unlink(missing_ok=True); log.unlink(missing_ok=True)
