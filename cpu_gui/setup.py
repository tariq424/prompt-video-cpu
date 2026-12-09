"""Install only the exact Three.js runtime used by the inherited Atlas kit."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
vendor=ROOT/'vendor';vendor.mkdir(exist_ok=True)
files={'three.module.js':'build/three.module.js','three.core.js':'build/three.core.js','LICENSE':'LICENSE'}
manifest={'package':'three','version':'0.187.0','files':{}}
for name,source in files.items():
    url='https://cdn.jsdelivr.net/npm/three@0.187.0/'+source
    dest=vendor/name
    if not dest.is_file():
        with urlopen(url,timeout=60) as r:data=r.read()
        dest.write_bytes(data)
    manifest['files'][name]={'url':url,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest()}
(vendor/'manifest.json').write_text(json.dumps(manifest,indent=2))
print('Local Three.js runtime ready; no generation service or GPU package installed.')
