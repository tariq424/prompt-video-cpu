"""CPU-only adapters around inherited STAGE and chart/card code."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from .planner import parameters, plan

ROOT=Path(__file__).resolve().parents[1]
HOME=Path(__file__).resolve().parent
WORK=ROOT/'cpu_workspace'
JOBS=WORK/'jobs'
CONFIG=json.loads((HOME/'config.json').read_text())
STAGE=ROOT/'app/studio/stage_kit'
ENGINES=[{'id':'stage','name':'STAGE · 3D scene','detail':'Software WebGL on the CPU; slower than hardware rendering.'},
         {'id':'motion','name':'Motion graphics · charts & slides','detail':'CPU chart/card renderer with fades and timed slides.'},
         {'id':'card','name':'Headline card','detail':'CPU text card with a gentle fade.'},
         {'id':'image','name':'Your image · CPU camera motion','detail':'Import a still, then animate pan/zoom on the CPU.'},
         {'id':'grok','name':'Grok · cloud still + CPU motion','detail':'One paid official Grok API image, then local CPU pan/zoom. Requires XAI_API_KEY.'},
         {'id':'imagebot','name':'Grok / ImageBot inbox · CPU motion','detail':'Read a chosen image from the standalone imagebot inbox. Does not drive an extension or bot.'},
         {'id':'koda','name':'Koda inbox · CPU motion','detail':'Read a chosen existing image from the standalone koda inbox. No Koda messages or requests.'}]
EXCLUDED=['Unreal','WanGP / diffusion / local image-to-video','Hunyuan3D / learned depth','GPU-only browser render paths',
          'Signed-in browser generation and agent-message automation']

def write_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8')
    os.replace(temporary,path)

def log(job,message):
    line=f'[{time.strftime("%H:%M:%S")}] {message}\n'
    with (job/'log.txt').open('a',encoding='utf-8') as f:f.write(line)

def env():
    cache=WORK/'cache';cache.mkdir(parents=True,exist_ok=True)
    return {**os.environ,'CUDA_VISIBLE_DEVICES':'-1','HIP_VISIBLE_DEVICES':'-1',
            'MPLCONFIGDIR':str(cache/'matplotlib'),'PYTHONDONTWRITEBYTECODE':'1',
            'OMP_NUM_THREADS':'3','OPENBLAS_NUM_THREADS':'3'}

def run(args,job,timeout=None):
    with (job/'log.txt').open('a',encoding='utf-8') as f:
        child=subprocess.Popen([str(a) for a in args],cwd=ROOT,env=env(),stdout=f,stderr=subprocess.STDOUT)
        try:
            code=child.wait(timeout=timeout or CONFIG['render_timeout_seconds'])
        except subprocess.TimeoutExpired:
            # Only the process tree created by this call is terminated.
            if os.name=='nt':subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],stdout=f,stderr=subprocess.STDOUT)
            else:child.kill()
            child.wait()
            raise
        if code:raise subprocess.CalledProcessError(code,args)

def stage_files(job,p,probe=False):
    content='window.CPU_PLAN = '+json.dumps(p,ensure_ascii=True)+';\n'
    if p['template']=='scenegraph':content+=(HOME/'scenegraph.js').read_text()
    elif p['template']=='room':content+=(HOME/'room.js').read_text()
    else:content+='window.STAGE_CONTENT = '+json.dumps(p['content'],ensure_ascii=True)+';\n'+(STAGE/'templates/scene-atlas.js').read_text(encoding='utf-8')
    (job/'scene.js').write_text(content,encoding='utf-8')
    write_json(job/'render.json',{**p,'probe':probe})

def cpu_probe():
    """No hardware fallback: absent/failed SwiftShader leaves STAGE disabled."""
    WORK.mkdir(parents=True,exist_ok=True)
    signature=hashlib.sha256((HOME/'render_cpu.mjs').read_bytes()+(HOME/'player.html').read_bytes()).hexdigest()
    saved=WORK/'capabilities.json'
    if saved.is_file():
        old=json.loads(saved.read_text())
        if old.get('signature')==signature and old.get('stage_cpu'):return old
    result={'signature':signature,'stage_cpu':False,'checked_at':time.strftime('%Y-%m-%dT%H:%M:%S'),'reason':''}
    try:
        if not shutil.which('node'):raise RuntimeError('Node.js is not installed.')
        if not (HOME/'vendor/three.module.js').is_file():raise RuntimeError('Run cpu_gui/setup.py to install the local Three.js files.')
        folder=WORK/'probe';folder.mkdir(parents=True,exist_ok=True)
        # A fresh software renderer is checked even when a preview frame is cached.
        p=plan(parameters({'prompt':'A stone room with a doorway, dolly camera.','engine':'stage','duration':3}))
        p.update(width=192,height=108)
        stage_files(folder,p,True)
        run(['node',HOME/'render_cpu.mjs',folder/'render.json'],folder,120)
        proof=json.loads((folder/'renderer.json').read_text())
        if 'SwiftShader' not in proof['renderer']:raise RuntimeError('Software driver was not verified.')
        result.update(stage_cpu=True,renderer=proof['renderer'],reason='Verified software-only WebGL renderer.')
    except Exception as e:result['reason']=str(e)
    write_json(saved,result)
    return result

def validate(job,p):
    video=job/'video.mp4'
    raw=subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_streams','-show_format','-of','json',str(video)],env=env())
    info=json.loads(raw)
    stream=next(s for s in info['streams'] if s['codec_type']=='video')
    expected=round(p['duration']*p['fps'])
    if int(stream['nb_read_frames'])!=expected:raise RuntimeError('Frame count does not match the requested duration.')
    if abs(float(info['format']['duration'])-expected/p['fps'])>.1:raise RuntimeError('Video duration verification failed.')
    if stream['width']!=p['width'] or stream['height']!=p['height']:raise RuntimeError('Video dimensions do not match.')
    run(['ffmpeg','-v','error','-xerror','-i',video,'-f','null','-'],job)
    from PIL import Image,ImageStat
    samples=[]
    for i,t in enumerate((0,p['duration']*.5,max(0,p['duration']-.2))):
        frame=job/f'preview_{i}.jpg'
        run(['ffmpeg','-y','-v','error','-ss',t,'-i',video,'-frames:v','1',frame],job)
        image=Image.open(frame).convert('L');stats=ImageStat.Stat(image)
        if stats.stddev[0]<3:raise RuntimeError('Rendered frame is blank or almost uniform.')
        samples.append({'second':t,'stddev':stats.stddev[0],'sha256':hashlib.sha256(frame.read_bytes()).hexdigest()})
    if p['engine']=='stage' and p.get('motion_expected',True) and len({s['sha256'] for s in samples})<2:raise RuntimeError('STAGE produced no visible motion.')
    write_json(job/'verification.json',{'frames':expected,'seconds':float(info['format']['duration']),
                'width':stream['width'],'height':stream['height'],'codec':stream['codec_name'],'cpu_only':True,
                'sha256':hashlib.sha256(video.read_bytes()).hexdigest(),'samples':samples})

def render_flat(job,p):
    # Load only the inherited standalone chart module, never the original app/config.
    os.environ['MPLCONFIGDIR']=env()['MPLCONFIGDIR']
    spec=importlib.util.spec_from_file_location('cpu_inherited_charts',ROOT/'app/studio/charts.py')
    charts=importlib.util.module_from_spec(spec);spec.loader.exec_module(charts)
    paths=[];total=round(p['duration']*p['fps']);count=len(p['slides'])
    for i,slide in enumerate(p['slides']):
        png=job/f'slide_{i}.png';charts.render(slide,png)
        frames=round((i+1)*total/count)-round(i*total/count)
        seconds=frames/p['fps'];mp4=job/f'slide_{i}.mp4'
        vf=f'scale={p["width"]}:{p["height"]}:force_original_aspect_ratio=decrease,pad={p["width"]}:{p["height"]}:(ow-iw)/2:(oh-ih)/2'
        # Start every slide visibly: an all-black boundary frame also makes
        # thumbnails/previews misleading and is caught by our frame QA.
        vf+=f',fade=t=out:st={max(0,seconds-.2)}:d=0.2'
        run(['ffmpeg','-y','-v','error','-loop','1','-i',png,'-vf',vf,'-r',p['fps'],'-frames:v',frames,'-c:v','libx264','-threads','3','-preset','veryfast','-pix_fmt','yuv420p',mp4],job)
        paths.append(mp4.name)
        log(job,f'Slide {i+1}/{count} encoded with CPU libx264.')
    concat=job/'concat.txt';concat.write_text(''.join(f"file '{name}'\n" for name in paths))
    run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',concat,'-c','copy','-movflags','+faststart',job/'video.mp4'],job)

def execute(job,notify=lambda **kw:None):
    p=json.loads((job/'plan.json').read_text())
    try:
        if p.get('needs_planning'):
            from .deepseek import interpret
            notify(status='running',phase='interpreting prompt',error=None)
            p=interpret(p,job,lambda message:log(job,message))
            write_json(job/'plan.json',p)
            log(job,'DeepSeek plan validated and checkpointed: '+p['summary'])
        notify(status='running',phase='rendering',error=None)
        log(job,f'Render {p["engine"]}: {p["width"]}x{p["height"]}, {p["duration"]}s at {p["fps"]}fps. CPU only.')
        if p['engine']=='stage':
            stage_files(job,p)
            run(['node',HOME/'render_cpu.mjs',job/'render.json'],job)
        elif p['engine'] in ('image','grok','imagebot','koda'):
            from .image_rungs import render_image
            render_image(job,p,run)
        else:render_flat(job,p)
        notify(phase='verifying')
        validate(job,p)
        notify(status='done',phase='complete',error=None)
        log(job,'DONE — duration, frames, dimensions, visible frames and full decode verified.')
    except Exception as e:
        log(job,f'FAILED: {type(e).__name__}: {e}')
        notify(status='failed',phase='failed',error=str(e))
        raise

if __name__=='__main__':
    print(json.dumps(cpu_probe(),indent=2))
