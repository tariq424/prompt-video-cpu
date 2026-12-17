import json
from pathlib import Path
import tempfile
import unittest
from .planner import parameters,plan
from .server import create_app

class PlannerTests(unittest.TestCase):
    def test_room_has_no_unrequested_props(self):
        p=plan(parameters({'prompt':'A stone temple floor. Dolly camera.'}))
        self.assertEqual(p['template'],'room')
        self.assertFalse(p['room']['columns'])
        self.assertFalse(p['room']['door'])
        self.assertNotIn('screen',json.dumps(p))
    def test_recognized_subjects(self):
        p=plan(parameters({'prompt':'A blue globe beside a phone. Orbit camera.'}))
        self.assertEqual([o['kind'] for o in p['content']['objects']],['globe','phone'])
        self.assertEqual(p['camera'],'orbit')
    def test_unknown_subject_stops_without_substitution(self):
        with self.assertRaises(ValueError):plan(parameters({'prompt':'A capybara doing a backflip'}))
    def test_chart_preserves_supplied_numbers(self):
        p=plan(parameters({'prompt':'Apples: 10, Oranges: -20, Pears: 15','engine':'motion'}))
        self.assertEqual(p['slides'][0]['values'],[10,-20,15])
    def test_long_text_is_not_silently_cropped(self):
        for engine in ('card','motion'):
            with self.subTest(engine=engine),self.assertRaises(ValueError):
                plan(parameters({'prompt':'long text '*60,'engine':engine}))
    def test_parameters_are_bounded(self):
        for change in ({'engine':'wangp'},{'engine':'unreal'},{'duration':100},{'fps':120},{'resolution':'9999x9999'},{'prompt':'x'},{'duration':float('nan')}):
            with self.subTest(change=change),self.assertRaises(ValueError):parameters({'prompt':'A stone room',**change})

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.app=create_app(self.root,{'stage_cpu':False,'reason':'test unavailable'},start_workers=False)
        self.client=self.app.test_client()
    def tearDown(self):self.tmp.cleanup()
    def make(self,engine='card'):
        return self.client.post('/api/jobs',json={'prompt':'A headline about a room','engine':engine,'duration':3})
    def test_health_and_ui(self):
        self.assertTrue(self.client.get('/health').json['cpu_only'])
        with self.client.get('/') as response:self.assertEqual(response.status_code,200)
    def test_cpu_allowlist_and_unavailable_stage_gate(self):
        catalog=self.client.get('/api/engines').json
        self.assertEqual([e['id'] for e in catalog['engines']],['stage','motion','card','image','grok','imagebot','koda'])
        self.assertEqual(self.make('stage').status_code,409)
        self.assertEqual(self.make('unreal').status_code,400)
    def test_prompt_and_plan_are_persisted(self):
        r=self.make();self.assertEqual(r.status_code,202)
        key=r.json['id'];detail=self.client.get('/api/jobs/'+key).json
        self.assertEqual(detail['plan']['engine'],'card')
        self.assertEqual(detail['status'],'queued')
        self.assertTrue((self.root/key/'plan.json').is_file())
        self.assertEqual(self.client.get('/api/jobs/'+key+'/video').status_code,409)
    def test_restart_recovery_and_no_double_resume(self):
        key=self.make().json['id'];p=self.root/key/'status.json'
        saved=json.loads(p.read_text());saved['status']='running';p.write_text(json.dumps(saved))
        original=(self.root/key/'plan.json').read_bytes()
        recovered=create_app(self.root,{'stage_cpu':False},start_workers=False).test_client()
        self.assertEqual(recovered.get('/api/jobs/'+key).json['status'],'interrupted')
        self.assertEqual(recovered.post('/api/jobs/'+key+'/resume',json={}).status_code,202)
        self.assertEqual(recovered.post('/api/jobs/'+key+'/resume',json={}).status_code,409)
        self.assertEqual((self.root/key/'plan.json').read_bytes(),original)
    def test_origin_host_content_and_paths(self):
        self.assertEqual(self.client.post('/api/jobs',json={'prompt':'hello'},headers={'Origin':'https://evil.example'}).status_code,403)
        self.assertEqual(self.client.get('/health',headers={'Host':'evil.example'}).status_code,403)
        self.assertEqual(self.client.post('/api/jobs',data='prompt=hello').status_code,415)
        self.assertEqual(self.client.get('/api/jobs/not-a-job').status_code,400)
        self.assertEqual(self.client.get('/api/jobs/123456789abc').status_code,404)
        self.assertEqual(self.client.post('/api/jobs',json=[]).status_code,400)

if __name__=='__main__':unittest.main()
