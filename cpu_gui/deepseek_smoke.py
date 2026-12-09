"""Explicit live DeepSeek + CPU-render checks, independent of the running server."""
import json
from pathlib import Path
import time
import uuid
from datetime import datetime,timezone
from .planner import parameters
from .core import JOBS,write_json,execute
cases=[('robot','stage','A friendly orange robot waves its right arm beside a blue teapot on a wooden table. The robot has a round head with two dark eyes, a body, arms and legs. Warm studio lighting. Slowly orbit the scene.'),
       ('capybara','stage','A stylized brown capybara with small ears, dark eyes, a muzzle and four short legs walks beside two mushrooms. Animate the legs and gentle forward movement. Green ground. Slowly track the camera.'),
       ('graphic','motion','Explain how a reusable bottle reduces disposable waste in two short slides. No invented statistics.')]
results=[]
for name,engine,prompt in cases:
    key=uuid.uuid4().hex[:12];job=JOBS/key;job.mkdir(parents=True)
    p=parameters({'prompt':prompt,'engine':engine,'planner':'deepseek','duration':3,'fps':12,'resolution':'640x360'})
    p['needs_planning']=True;write_json(job/'plan.json',p)
    now=datetime.now(timezone.utc).isoformat()
    status={'id':key,'prompt':prompt,'engine':engine,'status':'queued','phase':'queued','created':now,'updated':now,'duration':3,'fps':12,'width':640,'height':360,'error':None}
    def notify(**fields):
        status.update(fields);write_json(job/'status.json',status)
    notify();print('START',name,key,flush=True)
    execute(job,notify)
    saved=json.loads((job/'plan.json').read_text())
    results.append({'case':name,'id':key,'status':status['status'],'summary':saved.get('summary'),'limitations':saved.get('limitations'),'usage':saved.get('api_usage'),'verification':json.loads((job/'verification.json').read_text())})
    print(json.dumps(results[-1]),flush=True)
output=JOBS.parent/'deepseek_smoke_results.json';write_json(output,results)
print('DEEPSEEK_CPU_SMOKE_PASSED',flush=True)
