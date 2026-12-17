"""Isolated still-image rungs. No browser automation or agent messaging."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from PIL import Image, ImageOps

ENGINES = ('image', 'grok', 'imagebot', 'koda')
INBOXES = ('local', 'imagebot', 'koda')
MAX_BYTES = 16 * 1024 * 1024
MODEL = 'grok-imagine-image-2.0'

def inbox(work, provider):
    if provider not in INBOXES:
        raise ValueError('Unknown image inbox.')
    root = Path(work) / 'inbox' / provider
    root.mkdir(parents=True, exist_ok=True)
    return root

def asset_path(work, provider, name):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,119}\.(?:png|jpg|jpeg|webp)', name, re.I):
        raise ValueError('Choose an image filename from this provider inbox.')
    root = inbox(work, provider).resolve()
    path = root / name
    if path.is_symlink() or path.resolve().parent != root:
        raise ValueError('Image links outside the inbox are not allowed.')
    if not path.is_file():
        raise ValueError('Selected inbox image is missing. Refresh the image list.')
    return path

def normalize(data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError('Image must be no larger than 16 MiB.')
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > 24_000_000 or min(im.size) < 128:
                raise ValueError('Use an image at least 128 px on each side and at most 24 megapixels.')
            im = ImageOps.exif_transpose(im).convert('RGB')
            im.thumbnail((2560, 2560))
            buf = io.BytesIO(); im.save(buf, 'PNG')
            return buf.getvalue()
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError('Image could not be decoded.') from exc

def catalog(work):
    return {provider: sorted(p.name for p in inbox(work, provider).iterdir()
            if p.is_file() and not p.is_symlink() and p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'))
            for provider in INBOXES}

def snapshot(work, job, p):
    provider = {'image':'local', 'imagebot':'imagebot', 'koda':'koda'}[p['engine']]
    src = asset_path(work, provider, p.get('asset', ''))
    if src.stat().st_size > MAX_BYTES:
        raise ValueError('Selected image exceeds 16 MiB.')
    data = normalize(src.read_bytes())
    (job / 'source.png').write_bytes(data)
    receipt = {'provider':provider, 'filename':src.name, 'sha256':hashlib.sha256(data).hexdigest(),
               'mode':'read-only inbox import', 'agent_contacted':False}
    (job / 'source_receipt.json').write_text(json.dumps(receipt, indent=2))

def grok_ready():
    return bool(os.environ.get('XAI_API_KEY', '').strip())

def grok_image(job, p, transport=None):
    """One explicitly selected paid image; no URL fetching, retry or GPU fallback."""
    if (job / 'source.png').is_file():
        return  # resume does not buy another image
    marker = job / 'grok_attempt.json'
    if marker.exists():
        raise RuntimeError('A Grok request was already attempted. Create a new job explicitly to retry; resume will not charge again.')
    key = os.environ.get('XAI_API_KEY', '').strip()
    if not key and transport is None:
        raise ValueError('Set XAI_API_KEY in this standalone server environment for Grok. No request was sent.')
    marker.write_text(json.dumps({'model':MODEL, 'count':1, 'status':'attempted'}))
    payload = {'model':MODEL, 'prompt':p['image_prompt'], 'n':1, 'response_format':'b64_json',
               'aspect_ratio':'9:16' if p['height'] > p['width'] else '16:9'}
    try:
        if transport:
            result = transport(payload)
        else:
            req = Request('https://api.x.ai/v1/images/generations', data=json.dumps(payload).encode(),
                          headers={'Authorization':'Bearer '+key, 'Content-Type':'application/json'})
            with urlopen(req, timeout=120) as response:
                result = json.loads(response.read(24 * 1024 * 1024 + 1))
        data = normalize(base64.b64decode(result['data'][0]['b64_json'], validate=True))
    except HTTPError as exc:
        raise RuntimeError(f'Grok image request failed (HTTP {exc.code}); no automatic retry.') from None
    except (URLError, TimeoutError, KeyError, ValueError) as exc:
        raise RuntimeError('Grok did not return a usable base64 image; no automatic retry.') from None
    (job / 'source.png').write_bytes(data)
    receipt = {'provider':'grok official API', 'model':MODEL, 'count':1,
               'sha256':hashlib.sha256(data).hexdigest(), 'remote_generation':True,
               'usage':result.get('usage', {})}
    (job / 'source_receipt.json').write_text(json.dumps(receipt, indent=2))

def render_image(job, p, run):
    """CPU pan/zoom of a still: no generated object motion is claimed."""
    from .core import log
    if p['engine'] == 'grok':
        grok_image(job, p)
    if not (job / 'source.png').is_file():
        raise ValueError('Saved source image is missing. Create a new job with an inbox image.')
    total = round(p['duration'] * p['fps'])
    step = .12 / max(1, total - 1)
    motion = p.get('image_motion', 'zoom_in')
    z = f'1+on*{step}' if motion == 'zoom_in' else (f'1.12-on*{step}' if motion == 'zoom_out' else '1.12')
    x = f'(iw-iw/zoom)*on/{max(1,total-1)}' if motion == 'pan_right' else (
        f'(iw-iw/zoom)*(1-on/{max(1,total-1)})' if motion == 'pan_left' else '(iw-iw/zoom)/2')
    vf = (f'scale={p["width"]*2}:{p["height"]*2}:force_original_aspect_ratio=increase,'
          f'crop={p["width"]*2}:{p["height"]*2},'
          f"zoompan=z='{z}':x='{x}':y='(ih-ih/zoom)/2':d={total}:s={p['width']}x{p['height']}:fps={p['fps']},format=yuv420p")
    run(['ffmpeg','-y','-v','error','-filter_threads','1','-i',job/'source.png','-vf',vf,
         '-frames:v',total,'-an','-c:v','libx264','-threads','3','-preset','veryfast','-movflags','+faststart',job/'video.mp4'], job)
    log(job, 'Still image animated with CPU FFmpeg pan/zoom; no local model or agent contacted.')
