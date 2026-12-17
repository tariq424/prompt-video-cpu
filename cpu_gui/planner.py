"""Small, deterministic, offline planner. No model, network or invented data."""
import re

SUBJECTS = {
    'globe': r'\b(globe|earth|planet)\b', 'phone': r'\b(phone|smartphone)\b',
    'airliner': r'\b(airliner|airplane|aircraft|passenger jet)\b',
    'building': r'\b(building|city|skyscraper)\b', 'tower': r'\b(control tower|airport tower)\b',
    'document': r'\b(document|report|letter)\b', 'rack': r'\b(server rack|data cent(?:er|re))\b',
    'trees': r'\b(trees|forest|woodland)\b', 'rain': r'\b(rain|rainfall|storm)\b',
    'person': r'\b(person|people|figure)\b', 'clock': r'\b(clock)\b',
    'signal': r'\b(signal|radio|radar|broadcast)\b', 'sphere': r'\b(ball|sphere)\b',
    'box': r'\b(box|crate|cube)\b', 'cylinder': r'\b(cylinder|drum|tank)\b',
    'ring': r'\b(ring)\b', 'gauge': r'\b(gauge|dial)\b',
}
LOOKS = ('model', 'clay', 'paper', 'glass', 'neon')

def parameters(data):
    if not isinstance(data, dict): raise ValueError('Send a JSON object.')
    prompt = data.get('prompt')
    if not isinstance(prompt, str) or not 3 <= len(prompt.strip()) <= 4000:
        raise ValueError('Enter a prompt between 3 and 4000 characters.')
    engine = data.get('engine', 'stage')
    if engine not in ('stage', 'motion', 'card', 'image', 'grok', 'imagebot', 'koda'): raise ValueError('Unknown or GPU-only renderer.')
    duration, fps = data.get('duration', 4), data.get('fps', 12)
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not 3 <= duration <= 12:
        raise ValueError('Duration must be 3–12 seconds.')
    if fps not in (12, 15, 24) or isinstance(fps, bool): raise ValueError('Choose 12, 15 or 24 fps.')
    resolution = data.get('resolution', '640x360')
    if resolution not in ('640x360', '960x540', '360x640'): raise ValueError('Unsupported resolution.')
    width, height = map(int, resolution.split('x'))
    planner=data.get('planner','deepseek')
    if planner not in ('deepseek','offline'):raise ValueError('Unknown prompt planner.')
    result = {'prompt': prompt.strip(), 'engine': engine, 'planner':planner, 'duration': round(float(duration), 2),
            'fps': fps, 'width': width, 'height': height}
    if engine in ('image', 'grok', 'imagebot', 'koda'):
        result['asset'] = data.get('asset', '')
        if engine == 'grok' and data.get('confirm_paid_image') is not True:
            raise ValueError('Grok uses paid API credits. Explicitly confirm one image before submitting.')
        if engine == 'grok':result['confirm_paid_image'] = True
    return result

def plan(p):
    text = p['prompt']
    if p['engine'] in ('image', 'grok', 'imagebot', 'koda'):
        return {**p, 'planner':'offline image motion', 'image_prompt':text, 'image_motion':'zoom_in',
                'summary':'Still image with a gentle zoom.', 'limitations':['Camera pan/zoom only; no object animation.']}
    look = next((x for x in LOOKS if re.search(r'\b'+x+r'\b', text, re.I)), 'model')
    camera = next((x for x in ('orbit','crane','track','dolly') if re.search(r'\b'+x+r'\b', text, re.I)), 'dolly')
    result = {**p, 'planner': 'offline vocabulary planner', 'look': look, 'camera': camera,
              'note': 'No AI model or external generation service is called.'}
    if p['engine'] == 'stage':
        if re.search(r'\b(room|temple|interior|hall|floor)\b', text, re.I):
            if p['height'] > p['width']: raise ValueError('Room scenes currently use a landscape frame.')
            result.update(template='room', room={
                'stone': bool(re.search(r'\b(stone|temple|marble)\b',text,re.I)),
                'columns': bool(re.search(r'\b(columns?|pillars?)\b',text,re.I)),
                'door': bool(re.search(r'\b(door|doorway|entrance)\b',text,re.I)),
                'window': bool(re.search(r'\b(windows?|sunlight)\b',text,re.I)),
                'warm': bool(re.search(r'\b(warm|golden|sunset|torch)\b',text,re.I))})
        else:
            found = sorted(((m.start(),kind) for kind,rx in SUBJECTS.items() if (m:=re.search(rx,text,re.I))))
            kinds = [k for _,k in found][:5]
            if not kinds:
                raise ValueError('The offline STAGE planner does not recognize this subject. Try a room/temple, globe, phone, airliner, building, document, trees, rain, clock, signal or simple shapes. It will not substitute unrelated props.')
            n = len(kinds)
            objects = [{'kind':kind,'label':'','color':['blue','teal','orange','violet','green'][i],
                        'at':[round((i-(n-1)/2)*min(.75,1.6/max(n-1,1)),2),0],
                        'size':'l' if n==1 else 'm','enter':.2+i*.2,'motion':'rise'} for i,kind in enumerate(kinds)]
            for o in objects:
                if o['kind']=='gauge': o['value']=.65
            result.update(template='scene',content={'look':look,'camera':camera,'kicker':'','title':'','line':'',
                          'objects':objects,'duration':p['duration'],'width':p['width'],'height':p['height']})
    elif p['engine']=='motion':
        pairs = re.findall(r'([A-Za-z][A-Za-z ]{0,24}):\s*(-?\d+(?:\.\d+)?)',text)
        if pairs:
            if len(pairs)>8:raise ValueError('Use at most eight label: number pairs in one chart.')
            result['slides']=[{'kind':'bar','title':text.split(':')[0][:60],
                              'labels':[a.strip() for a,b in pairs[:8]],'values':[float(b) for a,b in pairs[:8]]}]
        else:
            chunks=[s.strip() for s in re.split(r'[.!?\n]+',text) if s.strip()]
            if len(chunks)>4 or any(len(s)>180 for s in chunks):
                raise ValueError('Use one to four short sentences (at most 180 characters each) for slides.')
            result['slides']=[{'kind':'title','title':s,'subtitle':'','credit':''} for s in chunks]
    else:
        if len(text)>180:raise ValueError('Keep a headline card to 180 characters or fewer.')
        result['slides']=[{'kind':'title','title':text,'subtitle':'','credit':''}]
    return result
