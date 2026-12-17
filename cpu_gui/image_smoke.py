"""Offline image-source integration smoke: real CPU videos, simulated Grok response."""
import base64
from datetime import datetime, timezone
import json
import uuid
from . import core, image_rungs
from .planner import parameters, plan
from .test_image_rungs import sample

def main():
    results=[]
    for engine, motion in [('image','zoom_in'),('imagebot','zoom_out'),('koda','pan_left'),('grok','pan_right')]:
        key=uuid.uuid4().hex[:12];job=core.JOBS/key;job.mkdir(parents=True)
        p=plan(parameters({'prompt':'Camera moves across an orange rectangle and teal circle.','engine':engine,
                           'confirm_paid_image':True,'duration':3,'planner':'offline'}))
        p['image_motion']=motion
        if engine=='grok':
            image_rungs.grok_image(job,p,lambda payload:{'data':[{'b64_json':base64.b64encode(sample()).decode()}]})
            receipt=json.loads((job/'source_receipt.json').read_text())
            receipt.update(provider='simulated Grok API fixture',remote_generation=False,fixture=True)
            core.write_json(job/'source_receipt.json',receipt)
            core.log(job,'TEST FIXTURE: simulated Grok response; no Grok API called.')
        else:
            provider={'image':'local','imagebot':'imagebot','koda':'koda'}[engine]
            name='smoke_geometric_fixture.png'
            (image_rungs.inbox(core.WORK,provider)/name).write_bytes(sample())
            p['asset']=name;image_rungs.snapshot(core.WORK,job,p)
        core.write_json(job/'plan.json',p)
        now=datetime.now(timezone.utc).isoformat()
        status={'id':key,'prompt':p['prompt']+' [test fixture]','engine':engine,'status':'queued','phase':'queued',
                'created':now,'updated':now,'duration':p['duration'],'fps':p['fps'],'width':p['width'],'height':p['height'],'error':None}
        def notify(**fields):
            status.update(fields);core.write_json(job/'status.json',status)
        notify();core.execute(job,notify)
        verification=json.loads((job/'verification.json').read_text())
        if len({s['sha256'] for s in verification['samples']})<2:
            raise RuntimeError('Image motion did not change sampled frames.')
        results.append({'engine':engine,'job':key,'motion':motion,'status':status['status'],'verification':verification,
                        'fixture':True,'remote_provider_called':False})
        print(engine,key,'PASS',flush=True)
    core.write_json(core.WORK/'image_smoke_results.json',results)

if __name__=='__main__':main()
