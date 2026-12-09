"""Real local API renders, one per adapter path; retained as GUI example jobs."""
import json
from pathlib import Path
import time
from urllib.request import Request,urlopen

BASE='http://127.0.0.1:42096'
def call(route,data=None):
    req=Request(BASE+route,data=json.dumps(data).encode() if data is not None else None,
                headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=15) as r:return json.load(r)

cases=[('stage_room',{'engine':'stage','prompt':'A stone temple room with a tiled floor, columns and a doorway. Warm light. Dolly camera.'}),
       ('stage_scene',{'engine':'stage','prompt':'A globe rotates beside a phone. Model look. Orbit camera.'}),
       ('motion_chart',{'engine':'motion','prompt':'Apples: 10, Oranges: 20, Pears: 15'}),
       ('motion_slides',{'engine':'motion','prompt':'First, describe the idea. Then bring it to life.'}),
       ('headline',{'engine':'card','prompt':'A separate CPU video studio'})]
results=[]
for name,body in cases:
    key=call('/api/jobs',{**body,'planner':'offline','duration':3,'fps':12,'resolution':'640x360'})['id']
    print('START',name,key,flush=True)
    deadline=time.monotonic()+900
    while time.monotonic()<deadline:
        detail=call('/api/jobs/'+key)
        if detail['status'] in ('done','failed'):
            result={'case':name,'id':key,'status':detail['status'],'verification':detail.get('verification'),'error':detail.get('error')}
            results.append(result);print(json.dumps(result),flush=True)
            if detail['status']!='done':raise RuntimeError(detail['log'])
            break
        time.sleep(2)
    else:raise RuntimeError('Smoke test timed out')
dest=Path(__file__).resolve().parents[1]/'cpu_workspace/smoke_results.json'
dest.write_text(json.dumps(results,indent=2))
print('ALL_REAL_RENDERS_PASSED',flush=True)
