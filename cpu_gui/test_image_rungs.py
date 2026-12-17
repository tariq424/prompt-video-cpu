import base64
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image, ImageDraw
from . import image_rungs as images
from .deepseek import validate
from .planner import parameters, plan
from .server import create_app

def sample():
    im=Image.new('RGB',(640,360),'#172740')
    draw=ImageDraw.Draw(im);draw.rectangle((50,50,250,300),fill='#ff8f30');draw.ellipse((300,70,590,330),fill='#22bbc0')
    buf=io.BytesIO();im.save(buf,'PNG');return buf.getvalue()

class ImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.client=create_app(self.root/'jobs',{'stage_cpu':False},False).test_client()
    def tearDown(self):self.tmp.cleanup()
    def upload(self,provider='local'):
        return self.client.post('/api/assets',json={'provider':provider,'data':base64.b64encode(sample()).decode()})
    def test_each_inbox_import_snapshot_and_provenance(self):
        for engine,provider in [('image','local'),('imagebot','imagebot'),('koda','koda')]:
            r=self.upload(provider);self.assertEqual(r.status_code,201)
            name=r.json['name'];self.assertIn(name,self.client.get('/api/assets').json['inboxes'][provider])
            r=self.client.post('/api/jobs',json={'prompt':'Pan past this image','engine':engine,'asset':name,'planner':'offline'})
            self.assertEqual(r.status_code,202)
            job=self.root/'jobs'/r.json['id'];before=(job/'source.png').read_bytes()
            images.asset_path(self.root,provider,name).write_bytes(b'changed after submission')
            self.assertEqual((job/'source.png').read_bytes(),before)
            receipt=json.loads((job/'source_receipt.json').read_text())
            self.assertFalse(receipt['agent_contacted']);self.assertEqual(receipt['provider'],provider)
    def test_traversal_and_invalid_image_rejected(self):
        for name in ('../secret.png','F:\\secret.png','not_found.png'):
            with self.assertRaises(ValueError):images.asset_path(self.root,'local',name)
        self.assertEqual(self.client.post('/api/assets',json={'data':'abcd'}).status_code,400)
        self.assertEqual(self.upload('../koda').status_code,400)
        self.assertEqual(self.client.post('/api/jobs',json={'prompt':'test image','engine':'koda','asset':'missing.png'}).status_code,400)
    def test_grok_paid_gate_and_missing_key(self):
        with self.assertRaises(ValueError):parameters({'prompt':'a robot','engine':'grok'})
        with patch.dict(os.environ,{'XAI_API_KEY':''}):
            r=self.client.post('/api/jobs',json={'prompt':'a robot','engine':'grok','confirm_paid_image':True})
            self.assertEqual(r.status_code,409)
            self.assertFalse(next(e for e in self.client.get('/api/engines').json['engines'] if e['id']=='grok')['available'])
    def test_one_cloud_call_and_resume_reuses_saved_image(self):
        job=self.root/'cloud';job.mkdir();calls=[]
        def transport(payload):
            calls.append(payload);return {'data':[{'b64_json':base64.b64encode(sample()).decode()}]}
        p={'image_prompt':'a robot','width':640,'height':360}
        images.grok_image(job,p,transport);images.grok_image(job,p,transport)
        self.assertEqual(len(calls),1);self.assertEqual(calls[0]['n'],1)
        self.assertEqual(json.loads((job/'source_receipt.json').read_text())['model'],images.MODEL)
    def test_uncertain_cloud_failure_never_retries(self):
        job=self.root/'cloud';job.mkdir();calls=[]
        def transport(payload):calls.append(payload);raise TimeoutError()
        p={'image_prompt':'robot','width':640,'height':360}
        for _ in range(2):
            with self.assertRaises(RuntimeError):images.grok_image(job,p,transport)
        self.assertEqual(len(calls),1)
    def test_deepseek_motion_schema_rejects_code_and_unknown_motion(self):
        p=parameters({'prompt':'pan across the still','engine':'image'})
        raw={'summary':'Camera pans right.','image_prompt':'a scenic still','image_motion':'pan_right','limitations':[]}
        self.assertEqual(validate(raw,p)['image_motion'],'pan_right')
        for bad in ({**raw,'image_motion':'execute'},{**raw,'code':'fetch()'}):
            with self.assertRaises(ValueError):validate(bad,p)

if __name__=='__main__':unittest.main()
