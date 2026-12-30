"""One-click timeline assembly followed by the established subtitle renderer."""
import json, tempfile, threading
from pathlib import Path
from assembly_engine import assemble
from subtitle_render import render, make_ass
from lyrics_model import audio_id, validate

def load_settings(root,audio,duration):
    folder=Path(root)/'lyrics'
    data=json.loads((folder/'timed_lyrics_v1.json').read_text(encoding='utf-8'))
    if data.get('version')!=1 or data.get('audio_sha256')!=audio_id(audio):
        raise ValueError('Saved lyrics belong to different audio or an unsupported version')
    rows=validate(data['rows'],duration)
    style=json.loads((folder/'subtitle_style_v1.json').read_text(encoding='utf-8'))
    make_ass(rows,style)  # preflight before lengthy assembly
    return rows,style

class CancelAdapter:
    def __init__(self,check): self.check=check
    def is_set(self): return self.check()
    def wait(self,seconds):
        if self.check(): return True
        threading.Event().wait(seconds)
        return self.check()

def export(args,settings,progress,cancel):
    if settings is None: return assemble(*args,progress=progress,cancel=cancel)
    rows,audio,output,resolution,fps,final=args
    output=Path(output); output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists(): raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix='.integrated-',dir=output.parent) as folder:
        intermediate=Path(folder)/'assembly.mp4'
        assemble(rows,audio,intermediate,resolution,fps,final,progress=lambda n,m:progress(int(n*.65),'Assembly: '+m),cancel=cancel)
        if cancel(): raise InterruptedError('Export cancelled')
        render(intermediate,output,*settings,rows[-1]['end'],CancelAdapter(cancel),lambda n:progress(65+int(n*.35),'Rendering subtitles'))
    return output
