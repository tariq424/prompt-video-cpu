import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from .deepseek import validate,interpret
from .planner import parameters
from .core import execute

def fixture():
    return {'summary':'A teapot assembled from a body, lid, spout and handle.','limitations':['Stylized primitive geometry.'],
      'background':'#152535','camera':{'move':'orbit','position':[5,3,6],'target':[0,1,0],'amount':.4},
      'groups':[{'id':'pot','name':'Teapot','position':[0,0,0],'animation':{'kind':'rotate','axis':'y','amplitude':.3}}],
      'meshes':[{'name':'Teapot body','group':'pot','shape':'sphere','size':[2,1.3,1.5],'position':[0,1,0],'color':'#3288ff'}]}

class DeepSeekTests(unittest.TestCase):
    def setUp(self):self.p=parameters({'prompt':'A blue teapot rotates','engine':'stage'})
    def test_subject_outside_old_vocabulary(self):
        p=validate(fixture(),self.p)
        self.assertEqual(p['template'],'scenegraph')
        self.assertEqual(p['planner'],'deepseek')
        self.assertFalse(p['needs_planning'])
    def test_forbidden_code_urls_and_runtime_overrides(self):
        for key,value in [('code','fetch("https://evil")'),('url','https://evil'),('hardware_gpu',True),('width',99999)]:
            raw=fixture();raw[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):validate(raw,self.p)
    def test_unknown_shape_and_bad_geometry(self):
        for field,value in [('shape','shader'),('size',[float('nan'),1,1]),('size',[0,1,1]),('position',[999,0,0]),('group','missing')]:
            raw=fixture();raw['meshes'][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate(raw,self.p)
    def test_cycles_empty_and_duplicate_groups_rejected(self):
        raw=fixture();raw['groups'][0]['parent']='pot'
        with self.assertRaises(ValueError):validate(raw,self.p)
        raw=fixture();raw['groups'].append(copy.deepcopy(raw['groups'][0]))
        with self.assertRaises(ValueError):validate(raw,self.p)
        raw=fixture();raw['meshes']=[]
        with self.assertRaises(ValueError):validate(raw,self.p)
    def test_invented_chart_values_rejected(self):
        p=parameters({'prompt':'Apples 10 and oranges 20','engine':'motion'})
        raw={'summary':'Chart','slides':[{'kind':'bar','title':'Fruit','labels':['A','B'],'values':[10,99]}]}
        with self.assertRaises(ValueError):validate(raw,p)
    def test_static_scene_supported(self):
        raw=fixture();raw['camera']['move']='static';raw['groups'][0]['animation']['kind']='none'
        raw['groups'][0]['animation']['cycles']=0
        self.assertFalse(validate(raw,self.p)['motion_expected'])
    def test_one_repair_and_receipt_no_executable_code(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def transport(payload):
                calls.append(payload)
                return {'model':'test-model','usage':{'total_tokens':12},'choices':[{'message':{'content':'not json' if len(calls)==1 else json.dumps(fixture())},'finish_reason':'stop'}]}
            result=interpret(self.p,Path(d),transport=transport)
            self.assertEqual(len(calls),2)
            self.assertEqual(len(result['api_usage']),2)
            self.assertTrue((Path(d)/'deepseek_response_2.json').exists())
    def test_failed_validation_stops_after_two_calls(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def transport(payload):
                calls.append(payload);return {'choices':[{'message':{'content':'{}'}}]}
            with self.assertRaises(RuntimeError):interpret(self.p,Path(d),transport=transport)
            self.assertEqual(len(calls),2)
    def test_missing_key_no_silent_fallback(self):
        with tempfile.TemporaryDirectory() as d,patch('cpu_gui.deepseek.credential',return_value=''):
            with self.assertRaisesRegex(RuntimeError,'No offline substitution'):interpret(self.p,Path(d))
    def test_queue_planning_failure_is_saved_and_never_renders(self):
        with tempfile.TemporaryDirectory() as d:
            job=Path(d);(job/'plan.json').write_text(json.dumps({**self.p,'needs_planning':True}))
            statuses=[]
            with patch('cpu_gui.deepseek.interpret',side_effect=RuntimeError('API unavailable')),patch('cpu_gui.core.run') as renderer:
                with self.assertRaises(RuntimeError):execute(job,lambda **kw:statuses.append(kw))
            self.assertEqual(statuses[-1]['status'],'failed')
            renderer.assert_not_called()
            self.assertTrue(json.loads((job/'plan.json').read_text())['needs_planning'])

if __name__=='__main__':unittest.main()
