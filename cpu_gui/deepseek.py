"""DeepSeek JSON planning only; no model-written executable code is accepted."""
import json
import math
import os
from pathlib import Path
import re
from urllib.error import HTTPError,URLError
from urllib.request import Request,urlopen

MODEL=os.environ.get('CPU_DEEPSEEK_MODEL','deepseek-flash')
API='https://api.deepseek.com/chat/completions'

def credential():
    value=os.environ.get('DEEPSEEK_API_KEY','').strip()
    if value:return value
    try:
        import keyring
        return keyring.get_password('ExplainerStudio','deepseek_api_key') or ''
    except Exception:return ''

def ready():return bool(credential())

SYSTEM='''You are the scene designer for a CPU-rendered short video. Interpret the user's actual scene and action,
not a keyword list. Return JSON only. Do not generate JavaScript, Python, shader code, URLs, imports, assets or tools.
Construct recognizable stylized subjects from multiple primitive parts: animals, robots, furniture, vehicles, rooms,
landscapes, machinery, abstract processes, etc. Preserve the requested subject, spatial relationships and action.
A capybara needs body/head/short legs/ears/eyes/muzzle, not a labelled sphere standing for it. A teapot needs a body,
lid, handle and spout: those are easy to compose with spheres, a cone/cylinder and a torus. Do not omit defining parts
and merely list their omission as a limitation. A room needs floors/walls,
not an unrelated cylinder or TV. Never invent factual claims, figures, labels or unrequested screens. No labels are needed.
Be honest about limitations in the limitations list: primitive stylization, no photorealism, fluid simulation or detailed faces.
Use at most 16 transform groups and 80 meshes, ideally 15-40 meshes. Keep triangles low. Coordinates are world units,
Y up, front generally positive Z. Keep the scene roughly inside x/z -6..6, y 0..6. Sizes are full width/height/depth.
Place supporting surfaces under subjects. Every group pivot is meaningful (e.g. shoulder for a waving arm).
Groups may parent to other groups by id, never form cycles. Mesh coordinates are local to their group.
Use multiple groups for separate animated parts. Animations must be genuine relevant motion, not camera-only when an
action is requested. For a wave use a shoulder group with swing rotation. For rolling use rotation and translate groups.
Animation rotation amplitudes and all rotation values are RADIANS. Avoid disconnected limbs and intersecting solids.
Camera is auto-fitted to subject meshes; its position/target indicate the viewing direction. Don't hide the subject in walls.
For STAGE return:
{"summary":"what is shown and what moves","limitations":["honest limitation"],
 "background":"#182332",
 "camera":{"move":"dolly|orbit|track|crane|static","position":[6,4,8],"target":[0,1,0],"amount":0.4},
 "groups":[{"id":"body","name":"subject body","parent":null,"position":[0,0,0],"rotation":[0,0,0],"scale":[1,1,1],
   "animation":{"kind":"none|rotate|swing|bob|translate|pulse","axis":"x|y|z","amplitude":0.3,"cycles":1,"end":[0,0,0]}}],
 "meshes":[{"name":"subject part","group":"body","shape":"box|sphere|cylinder|cone|torus",
   "size":[1,1,1],"position":[0,1,0],"rotation":[0,0,0],"color":"#c49463","role":"subject|set"}]}
All meshes must have a group. Every group must have meshes or descendants with meshes. Choose solid hex colors.
For motion graphics or headline cards return instead:
{"summary":"what the graphic communicates","limitations":[],"slides":[
 {"kind":"title","title":"short text","subtitle":"optional short text","credit":""}
 OR {"kind":"bar","title":"chart title","labels":["one","two"],"values":[10,20]}]}
Use 1-4 slides (headline card: exactly one title). Titles <=140 characters, subtitles <=180. Charts need 2-8 explicit
user-supplied values, never invented data. Do not use a title slide as a substitute for a requested STAGE scene.
For image, grok, imagebot or koda engines return instead:
{"summary":"still composition and camera movement", "limitations":["Camera pan/zoom only; no object animation."],
 "image_prompt":"a detailed single still image prompt preserving the user's subject and style",
 "image_motion":"zoom_in|zoom_out|pan_left|pan_right"}.
For inbox images you cannot see the image: do not claim what it actually depicts. Only describe the intended camera movement.
The server, not you, sets duration, resolution, fps, CPU flags and output paths.'''

def fields(obj,allowed,required=()):
    if not isinstance(obj,dict) or set(obj)-set(allowed) or set(required)-set(obj):
        raise ValueError('Invalid fields in DeepSeek scene data.')
    return obj

def number(x,low,high):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or not low<=x<=high:
        raise ValueError('DeepSeek returned an invalid or excessive geometry value.')
    return float(x)

def vector(v,low=-12,high=12):
    if not isinstance(v,list) or len(v)!=3:raise ValueError('Geometry vectors need three finite numbers.')
    return [number(x,low,high) for x in v]

def text(t,limit):
    if not isinstance(t,str) or not t.strip() or len(t)>limit:raise ValueError('Invalid scene description or label.')
    return t.strip()

def color(c):
    if not isinstance(c,str) or not re.fullmatch(r'#[a-fA-F0-9]{6}',c):raise ValueError('Use a solid hex color.')
    return c

def validate(raw,p):
    base={**p,'planner':'deepseek','needs_planning':False,'model':MODEL,
          'note':'DeepSeek interprets the prompt remotely; all local rendering is CPU-only.'}
    if p['engine'] in ('image', 'grok', 'imagebot', 'koda'):
        fields(raw, ('summary','limitations','image_prompt','image_motion'), ('summary','image_prompt','image_motion'))
        if raw['image_motion'] not in ('zoom_in','zoom_out','pan_left','pan_right'):
            raise ValueError('Unsupported still camera motion.')
        base.update(image_prompt=text(raw['image_prompt'],4000),image_motion=raw['image_motion'])
    elif p['engine']!='stage':
        fields(raw,('summary','limitations','slides'),('summary','slides'))
        slides=raw['slides']
        if not isinstance(slides,list) or not 1<=len(slides)<=4:raise ValueError('DeepSeek must provide 1-4 slides.')
        if p['engine']=='card' and (len(slides)!=1 or slides[0].get('kind')!='title'):raise ValueError('Headline cards require one title slide.')
        clean=[]
        supplied={float(x) for x in re.findall(r'-?\d+(?:\.\d+)?',p['prompt'])}
        for s in slides:
            if s.get('kind')=='bar':
                fields(s,('kind','title','labels','values'),('kind','title','labels','values'))
                if not isinstance(s['labels'],list) or not isinstance(s['values'],list) or not 2<=len(s['labels'])==len(s['values'])<=8:raise ValueError('Invalid chart data.')
                vals=[number(x,-1e12,1e12) for x in s['values']]
                if not set(vals)<=supplied:raise ValueError('DeepSeek invented chart values not supplied in the prompt.')
                clean.append({'kind':'bar','title':text(s['title'],140),'labels':[text(x,30) for x in s['labels']],'values':vals})
            else:
                fields(s,('kind','title','subtitle','credit'),('kind','title'))
                if s['kind']!='title':raise ValueError('Unsupported CPU graphic type.')
                clean.append({'kind':'title','title':text(s['title'],140),'subtitle':text(s['subtitle'],180) if s.get('subtitle') else '', 'credit':''})
        base.update(slides=clean)
    else:
        fields(raw,('summary','limitations','background','camera','groups','meshes'),('summary','camera','groups','meshes'))
        cam=fields(raw['camera'],('move','position','target','amount'),('move','position','target'))
        if cam['move'] not in ('dolly','orbit','track','crane','static'):raise ValueError('Unsupported camera move.')
        camera={'move':cam['move'],'position':vector(cam['position']),'target':vector(cam['target']), 'amount':number(cam.get('amount',.4),0,2)}
        if sum((a-b)**2 for a,b in zip(camera['position'],camera['target']))<.1:raise ValueError('Camera position and target coincide.')
        groups=raw['groups'];meshes=raw['meshes']
        if not isinstance(groups,list) or not 1<=len(groups)<=16 or not isinstance(meshes,list) or not 1<=len(meshes)<=80:
            raise ValueError('Scene must use 1-16 groups and 1-80 meshes.')
        ids=set();out_groups=[]
        for g in groups:
            fields(g,('id','name','parent','position','rotation','scale','animation'),('id','name','position'))
            ident=g['id']
            if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,39}',ident) or ident in ids:raise ValueError('Invalid or duplicate group identifier.')
            ids.add(ident)
            a=fields(g.get('animation',{'kind':'none'}),('kind','axis','amplitude','cycles','end'),('kind',))
            if a['kind'] not in ('none','rotate','swing','bob','translate','pulse') or a.get('axis','y') not in ('x','y','z'):raise ValueError('Unsupported animation.')
            anim={'kind':a['kind'],'axis':a.get('axis','y'),'amplitude':number(a.get('amplitude',.3),-6.3,6.3),
                  'cycles':number(a.get('cycles',1),0,4),'end':vector(a.get('end',[0,0,0]),-4,4)}
            if anim['kind'] in ('swing','bob','pulse') and anim['cycles']==0:raise ValueError('Oscillating animations need positive cycles.')
            if anim['kind'] in ('bob','pulse') and abs(anim['amplitude'])>1:raise ValueError('Animation would distort or displace geometry excessively.')
            out_groups.append({'id':ident,'name':text(g['name'],100),'parent':g.get('parent'),'position':vector(g['position']),
                 'rotation':vector(g.get('rotation',[0,0,0]),-6.3,6.3),'scale':vector(g.get('scale',[1,1,1]),.1,4),'animation':anim})
        parents={g['id']:g['parent'] for g in out_groups}
        for ident in ids:
            seen=set();node=ident
            while node is not None:
                if not isinstance(node,str) or node not in ids or node in seen:raise ValueError('Group parents must exist and cannot form cycles.')
                seen.add(node);node=parents[node]
        out_meshes=[]
        for m in meshes:
            fields(m,('name','group','shape','size','position','rotation','color','role'),('name','group','shape','size','position','color'))
            if m['group'] not in ids or m['shape'] not in ('box','sphere','cylinder','cone','torus'):raise ValueError('Unsupported or unparented geometry.')
            if m.get('role','subject') not in ('subject','set'):raise ValueError('Invalid mesh role.')
            out_meshes.append({'name':text(m['name'],100),'group':m['group'],'shape':m['shape'],'size':vector(m['size'],.03,16),
                'position':vector(m['position']),'rotation':vector(m.get('rotation',[0,0,0]),-6.3,6.3),'color':color(m['color']),'role':m.get('role','subject')})
        if not any(m['role']=='subject' for m in out_meshes):raise ValueError('Scene must have a visible subject.')
        populated={m['group'] for m in out_meshes}
        for ident in list(populated):
            while parents[ident] is not None:ident=parents[ident];populated.add(ident)
        if populated!=ids:raise ValueError('Scene contains empty groups.')
        base.update(template='scenegraph',scenegraph={'camera':camera,'groups':out_groups,'meshes':out_meshes,'background':color(raw.get('background','#182332'))},
                    motion_expected=camera['move']!='static' or any(g['animation']['kind']!='none' for g in out_groups))
    base['summary']=text(raw['summary'],500)
    limitations=raw.get('limitations',[])
    if not isinstance(limitations,list) or len(limitations)>6:raise ValueError('Invalid limitations list.')
    base['limitations']=[text(x,240) for x in limitations]
    return base

def interpret(p,job,notify=lambda message:None,transport=None):
    key=credential() if transport is None else 'offline-test'
    if not key:raise RuntimeError('DeepSeek API key is missing. Set DEEPSEEK_API_KEY or save it in the Windows credential vault. No offline substitution was made.')
    messages=[{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps({'engine':p['engine'],'prompt':p['prompt'],'duration_seconds':p['duration'],'aspect':f'{p["width"]}:{p["height"]}'})}]
    usage=[]
    for attempt in range(2):
        notify(f'DeepSeek interpreting the prompt (attempt {attempt+1}/2). Local renderer remains CPU-only.')
        payload={'model':MODEL,'messages':messages,'max_tokens':7000,'response_format':{'type':'json_object'},'thinking':{'type':'disabled'},'temperature':.3,'stream':False}
        try:
            if transport:response=transport(payload)
            else:
                req=Request(API,data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
                with urlopen(req,timeout=120) as r:response=json.load(r)
        except HTTPError as e:
            message={401:'DeepSeek authentication failed.',402:'DeepSeek account has insufficient credit.',429:'DeepSeek is rate limited; resume later.'}.get(e.code,f'DeepSeek returned HTTP {e.code}.')
            raise RuntimeError(message+' No substitute planner was used.') from None
        except (URLError,TimeoutError) as e:raise RuntimeError('DeepSeek connection timed out or failed. Resume the saved job later.') from None
        content=response['choices'][0]['message'].get('content') or ''
        usage.append(response.get('usage',{}))
        (job/f'deepseek_response_{attempt+1}.json').write_text(json.dumps({'model':response.get('model',MODEL),'usage':response.get('usage',{}),'content':content},indent=2),encoding='utf-8')
        try:
            if response['choices'][0].get('finish_reason')=='length':raise ValueError('Scene JSON was truncated; simplify the geometry.')
            result=validate(json.loads(content),p)
            result.update(model=response.get('model',MODEL),api_usage=usage)
            return result
        except (ValueError,TypeError,KeyError) as e:
            if attempt:raise RuntimeError('DeepSeek could not provide a valid renderable scene after one repair: '+str(e)) from None
            notify('Scene validation requested one bounded JSON repair: '+str(e))
            messages.extend([{'role':'assistant','content':content},{'role':'user','content':'Repair the JSON scene. Validation error: '+str(e)+'. Return the complete corrected JSON only; simplify instead of adding geometry.'}])
    raise RuntimeError('No valid DeepSeek scene.')
