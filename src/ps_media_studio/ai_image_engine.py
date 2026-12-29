"""Single-image adapters. No automatic retries of billable requests."""
import os, json, base64, time, urllib.request, urllib.parse
from pathlib import Path
from datetime import date

HOME = Path.home()/'.ps_media_studio'
PROVIDERS = ['OpenAI', 'Google Imagen', 'FLUX (fal.ai)', 'ComfyUI']

def request(url, payload=None, headers=None):
    h = dict(headers or {})
    if payload is not None: h['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(), headers=h)
    with urllib.request.urlopen(req, timeout=180) as r:
        data = r.read(50*1024*1024+1)
    if len(data)>50*1024*1024: raise ValueError('Response too large')
    return data

def api(url, payload=None, headers=None):
    return json.loads(request(url,payload,headers))

def reserve(cost, limit):
    HOME.mkdir(parents=True, exist_ok=True)
    p=HOME/'image_budget.json'; month=date.today().strftime('%Y-%m')
    d=json.loads(p.read_text()) if p.exists() else {}
    used=int(d.get(month,0)); amount=round(cost*100)
    if amount<=0 or used+amount>round(limit*100): raise ValueError('Estimated monthly budget exceeded or invalid cost')
    d[month]=used+amount; tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(d)); tmp.replace(p)
    return d[month]/100

def key(name):
    value=os.getenv(name)
    if not value: raise ValueError('Set environment variable '+name+' and restart VS Code')
    return value

def generate(provider, prompt, model, workflow='', cost=0, limit=750):
    if not prompt.strip(): raise ValueError('Prompt is empty')
    if provider=='OpenAI':
        headers={'Authorization':'Bearer '+key('OPENAI_API_KEY')}; reserve(cost,limit)
        d=api('https://api.openai.com/v1/images/generations', {'model':model,'prompt':prompt,'size':'1536x1024','n':1,'quality':'medium'},headers)
        return base64.b64decode(d['data'][0]['b64_json'])
    if provider=='Google Imagen':
        headers={'x-goog-api-key':key('GEMINI_API_KEY')}; reserve(cost,limit)
        d=api('https://generativelanguage.googleapis.com/v1beta/models/'+urllib.parse.quote(model,safe='')+':predict',{'instances':[{'prompt':prompt}],'parameters':{'sampleCount':1,'aspectRatio':'16:9'}},headers)
        return base64.b64decode(d['predictions'][0]['bytesBase64Encoded'])
    if provider=='FLUX (fal.ai)':
        headers={'Authorization':'Key '+key('FAL_KEY')}; reserve(cost,limit)
        d=api('https://fal.run/'+model,{'prompt':prompt,'image_size':'landscape_16_9','num_images':1},headers)
        url=d['images'][0]['url']; parsed=urllib.parse.urlparse(url)
        if parsed.scheme!='https': raise ValueError('Invalid image URL')
        return request(url)
    if provider=='ComfyUI':
        if not workflow.strip():
            raise ValueError(
                'Please select a ComfyUI API workflow JSON file.'
            )

        workflow_path = Path(workflow).expanduser()

        if not workflow_path.is_file():
            raise ValueError(
                'ComfyUI workflow file does not exist.'
            )

        graph = json.loads(
            workflow_path.read_text(encoding='utf-8-sig')
        )
        def replace(x):
            if isinstance(x,dict): return {k:replace(v) for k,v in x.items()}
            if isinstance(x,list): return [replace(v) for v in x]
            return prompt if x=='__PS_PROMPT__' else x
        if '__PS_PROMPT__' not in json.dumps(graph): raise ValueError('Workflow needs __PS_PROMPT__ in positive text input')
        base='http://127.0.0.1:8188'; ident=api(base+'/prompt',{'prompt':replace(graph)})['prompt_id']
        for _ in range(180):
            h=api(base+'/history/'+ident).get(ident,{})
            if h:
                for output in h.get('outputs',{}).values():
                    for im in output.get('images',[]):
                        return request(base+'/view?'+urllib.parse.urlencode({k:im[k] for k in ('filename','subfolder','type')}))
                raise ValueError('ComfyUI completed without image')
            time.sleep(2)
        raise TimeoutError('ComfyUI job still pending or timed out')
    raise ValueError('Unknown provider')
