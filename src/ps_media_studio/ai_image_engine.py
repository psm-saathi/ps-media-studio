
"""PS Media Studio v0.6.3 - AI Image Engine."""

import os
import json
import base64
import time
import secrets
import urllib.request
import urllib.parse
import urllib.error

from pathlib import Path
from datetime import date


HOME = Path.home() / '.ps_media_studio'

PROVIDERS = [
    'ComfyUI',
    'OpenAI',
    'Google Imagen',
    'FLUX (fal.ai)'
]

DEFAULT_OPENAI_MODEL = 'gpt-image-2.6-flare'

OPENAI_MODELS = [
    'gpt-image-2.6-flare',
    'gpt-image-2.6-sunburst',
    'gpt-image-2.5-flare',
    'gpt-image-2.5-sunburst',
    'gpt-image-2'
]

DEFAULT_WORKFLOW = (
    r'G:\AI-Studio\Workflows\PS_Media_SD15_API.json'
)

NEGATIVE = (
    'blurry, low quality, distorted, text, watermark'
)

SIZES = {
    'Landscape': (768, 432),
    'Portrait': (432, 768),
    'Square': (512, 512)
}

OPENAI_SIZES = {
    'Landscape': '1536x864',
    'Portrait': '864x1536',
    'Square': '1024x1024'
}


def server_ready():
    try:
        with urllib.request.urlopen(
            'http://127.0.0.1:8188/system_stats',
            timeout=2
        ) as r:
            return 'system' in json.load(r)
    except Exception:
        return False


def request(url, payload=None, headers=None):
    h = dict(headers or {})

    if payload is not None:
        h['Content-Type'] = 'application/json'

    req = urllib.request.Request(
        url,
        data=(
            None if payload is None
            else json.dumps(payload).encode('utf-8')
        ),
        headers=h
    )

    try:
        with urllib.request.urlopen(
            req, timeout=300
        ) as r:
            data = r.read(50 * 1024 * 1024 + 1)

    except urllib.error.HTTPError as e:
        raw = e.read(16384).decode(
            'utf-8', errors='replace'
        )

        try:
            details = json.loads(raw)
            error = details.get('error', details)

            if isinstance(error, dict):
                message = error.get('message', str(error))
                code = error.get('code', '')
            else:
                message = str(error)
                code = ''

        except Exception:
            message = raw
            code = ''

        for name in (
            'OPENAI_API_KEY',
            'GEMINI_API_KEY',
            'FAL_KEY'
        ):
            secret = os.getenv(name)
            if secret:
                message = message.replace(
                    secret, '[REDACTED]'
                )

        raise RuntimeError(
            f'HTTP {e.code}: {message[:2000]}'
            f'\nError code: {code}'
        ) from None

    except urllib.error.URLError as e:
        raise ConnectionError(
            f'Connection failed: {e.reason}'
        ) from None

    if len(data) > 50 * 1024 * 1024:
        raise ValueError('Response too large')

    return data


def api(url, payload=None, headers=None):
    return json.loads(
        request(url, payload, headers)
    )


def reserve(cost, limit):
    HOME.mkdir(parents=True, exist_ok=True)

    p = HOME / 'image_budget.json'
    month = date.today().strftime('%Y-%m')

    d = json.loads(p.read_text()) if p.exists() else {}

    used = int(d.get(month, 0))
    amount = round(cost * 100)

    if amount <= 0:
        raise ValueError(
            'Enter a valid estimated request cost.'
        )

    if used + amount > round(limit * 100):
        raise ValueError(
            'Estimated monthly budget exceeded.'
        )

    d[month] = used + amount

    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d))
    tmp.replace(p)

    return d[month] / 100


def key(name):
    value = os.getenv(name)

    if not value:
        raise ValueError(
            'Set environment variable '
            + name
            + ' and restart VS Code.'
        )

    return value


def generate(
    provider,
    prompt,
    model,
    workflow='',
    cost=0,
    limit=750,
    aspect='Landscape',
    negative=NEGATIVE,
    quality='medium',
    references=()
):

    if not prompt.strip():
        raise ValueError('Prompt is empty')

    if aspect not in SIZES:
        raise ValueError('Invalid image format')

    if references and provider != 'OpenAI':
        raise ValueError('Reference images currently require OpenAI.')

    # OPENAI IMAGE GENERATION

    if provider == 'OpenAI':

        model = model.strip()

        if not model or model == 'gpt-image-1':
            model = DEFAULT_OPENAI_MODEL

        if model not in OPENAI_MODELS:
            raise ValueError(
                'Select a supported OpenAI image model.'
            )

        if quality not in (
            'low', 'medium', 'high',
            'xhigh', 'max', 'auto'
        ):
            raise ValueError('Invalid image quality')

        if model == 'gpt-image-2' and quality in (
            'xhigh', 'max'
        ):
            raise ValueError(
                'This model does not support that quality.'
            )

        headers = {
            'Authorization':
                'Bearer ' + key('OPENAI_API_KEY')
        }

        payload = {
            'model': model,
            'prompt': prompt,
            'size': OPENAI_SIZES[aspect],
            'quality': quality,
            'n': 1,
            'output_format': 'png'
        }

        endpoint = 'generations'
        if references:
            if len(references) > 8:
                raise ValueError('Select at most eight references.')
            if sum(len(b) for b in references) > 20 * 1024 * 1024:
                raise ValueError('Reference images exceed 20 MB total.')
            payload['images'] = [{'image_url': 'data:image/png;base64,' + base64.b64encode(b).decode('ascii')} for b in references]
            endpoint = 'edits'
        reserve(cost, limit)

        d = api(
            'https://api.openai.com/v1/images/' + endpoint,
            payload,
            headers
        )

        return base64.b64decode(
            d['data'][0]['b64_json']
        )

    # GOOGLE IMAGEN

    if provider == 'Google Imagen':

        headers = {
            'x-goog-api-key': key('GEMINI_API_KEY')
        }

        reserve(cost, limit)

        d = api(
            'https://generativelanguage.googleapis.com/'
            'v1beta/models/'
            + urllib.parse.quote(model, safe='')
            + ':predict',
            {
                'instances': [
                    {'prompt': prompt}
                ],
                'parameters': {
                    'sampleCount': 1,
                    'aspectRatio': {
                        'Landscape': '16:9',
                        'Portrait': '9:16',
                        'Square': '1:1'
                    }[aspect]
                }
            },
            headers
        )

        return base64.b64decode(
            d['predictions'][0]['bytesBase64Encoded']
        )

    # FLUX

    if provider == 'FLUX (fal.ai)':

        headers = {
            'Authorization': 'Key ' + key('FAL_KEY')
        }

        reserve(cost, limit)

        d = api(
            'https://fal.run/' + model,
            {
                'prompt': prompt,
                'image_size': {
                    'Landscape': 'landscape_16_9',
                    'Portrait': 'portrait_16_9',
                    'Square': 'square_hd'
                }[aspect],
                'num_images': 1
            },
            headers
        )

        url = d['images'][0]['url']
        parsed = urllib.parse.urlparse(url)

        if parsed.scheme != 'https':
            raise ValueError('Invalid image URL')

        return request(url)

    # LOCAL COMFYUI

    if provider == 'ComfyUI':

        if not workflow.strip():
            raise ValueError(
                'Please select a ComfyUI API workflow.'
            )

        workflow_path = Path(workflow).expanduser()

        if not workflow_path.is_file():
            raise ValueError(
                'ComfyUI workflow file does not exist.'
            )

        graph = json.loads(
            workflow_path.read_text(
                encoding='utf-8-sig'
            )
        )

        if not server_ready():
            raise ConnectionError(
                'Start ComfyUI on port 8188 first.'
            )

        for node, kind in [
            ('2', 'CLIPTextEncode'),
            ('3', 'CLIPTextEncode'),
            ('4', 'EmptyLatentImage'),
            ('5', 'KSampler')
        ]:
            if graph.get(node, {}).get(
                'class_type'
            ) != kind:
                raise ValueError(
                    'Select the PS Media SD15 API workflow.'
                )

        w, h = SIZES[aspect]

        graph['4']['inputs'].update(
            width=w,
            height=h,
            batch_size=1
        )

        graph['5']['inputs']['seed'] = (
            secrets.randbits(63)
        )

        graph['3']['inputs']['text'] = negative

        def replace(x):

            if isinstance(x, dict):
                return {
                    k: replace(v)
                    for k, v in x.items()
                }

            if isinstance(x, list):
                return [replace(v) for v in x]

            return (
                prompt if x == '__PS_PROMPT__'
                else x
            )

        if '__PS_PROMPT__' not in json.dumps(graph):
            raise ValueError(
                'Workflow needs __PS_PROMPT__ '
                'in positive text input.'
            )

        base = 'http://127.0.0.1:8188'

        ident = api(
            base + '/prompt',
            {'prompt': replace(graph)}
        )['prompt_id']

        for _ in range(900):

            h = api(
                base + '/history/' + ident
            ).get(ident, {})

            if h:
                for output in h.get(
                    'outputs', {}
                ).values():

                    for im in output.get('images', []):

                        return request(
                            base + '/view?'
                            + urllib.parse.urlencode({
                                k: im[k]
                                for k in (
                                    'filename',
                                    'subfolder',
                                    'type'
                                )
                            })
                        )

                raise ValueError(
                    'ComfyUI completed without image: '
                    + str(h.get('status', {}))[:1000]
                )

            time.sleep(2)

        raise TimeoutError(
            'ComfyUI job still pending or timed out.'
        )

    raise ValueError('Unknown provider')
