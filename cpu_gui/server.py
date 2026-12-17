"""Independent local prompt-to-video application; never starts the old Studio."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import socket
import threading
import uuid
import base64
from flask import Flask,jsonify,request,send_file
from werkzeug.serving import make_server
from .core import ROOT,HOME,WORK,JOBS,CONFIG,ENGINES,EXCLUDED,cpu_probe,execute,write_json,log
from .planner import parameters,plan

def create_app(work=None,capabilities=None,start_workers=True):
    jobs=Path(work or JOBS);jobs.mkdir(parents=True,exist_ok=True)
    app=Flask(__name__)
    app.config['MAX_CONTENT_LENGTH']=24*1024*1024
    media_work=jobs.parent
    caps=capabilities if capabilities is not None else cpu_probe()
    executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cpu-render') if start_workers else None
    lock=threading.RLock()

    def folder(key):
        if not re.fullmatch(r'[0-9a-f]{12}',key):raise ValueError('Invalid job ID.')
        p=jobs/key
        if not (p/'status.json').is_file():raise FileNotFoundError('Job not found.')
        return p

    def update(p,**fields):
        with lock:
            s=json.loads((p/'status.json').read_text());s.update(fields,updated=datetime.now(timezone.utc).isoformat())
            write_json(p/'status.json',s)

    def worker(p):
        try:execute(p,lambda **fields:update(p,**fields))
        except Exception:pass  # execute persists the failure before returning

    def submit(p):
        if executor:executor.submit(worker,p)

    # A restart never silently renders or deletes an interrupted job.
    for status in jobs.glob('*/status.json'):
        try:
            if json.loads(status.read_text()).get('status') in ('queued','running'):
                update(status.parent,status='interrupted',phase='interrupted',error='The app stopped. Resume keeps the saved plan and completed frames.')
        except (ValueError,OSError):pass

    @app.before_request
    def local_only():
        host=request.host.split(':')[0]
        if host not in ('127.0.0.1','localhost'):return jsonify(error='Localhost only.'),403
        if request.method=='POST':
            origin=request.headers.get('Origin')
            if origin and origin not in (f'http://127.0.0.1:{CONFIG["port"]}',f'http://localhost:{CONFIG["port"]}'):
                return jsonify(error='Cross-origin requests are not accepted.'),403
            if not request.is_json:return jsonify(error='Use application/json.'),415

    @app.errorhandler(ValueError)
    def bad(e):return jsonify(error=str(e)),400

    @app.errorhandler(FileNotFoundError)
    def missing(e):return jsonify(error=str(e)),404

    @app.get('/')
    def index():return send_file(HOME/'index.html')

    @app.get('/health')
    def health():return jsonify(app='CPU Prompt Studio',port=CONFIG['port'],pid=os.getpid(),cpu_only=True)

    @app.get('/api/engines')
    def engines():
        from .deepseek import ready,MODEL
        values=[]
        for e in ENGINES:
            available=e['id']!='stage' or bool(caps.get('stage_cpu'))
            from .image_rungs import grok_ready
            reason=caps.get('reason','') if e['id']=='stage' else e['detail']
            if e['id']=='grok':
                available=grok_ready()
                reason='Ready; paid remote image generation.' if available else 'Missing XAI_API_KEY; no cloud request will be sent.'
            values.append({**e,'available':available,'reason':reason})
        return jsonify(engines=values,excluded=EXCLUDED,software_renderer=caps.get('renderer',''),planner='deepseek',deepseek_ready=ready(),deepseek_model=MODEL,port=CONFIG['port'])

    @app.get('/api/assets')
    def assets():
        from .image_rungs import catalog
        return jsonify(inboxes=catalog(media_work))

    @app.post('/api/assets')
    def import_asset():
        from .image_rungs import normalize,inbox
        data=request.get_json(silent=True)
        if not isinstance(data,dict):raise ValueError('Send a JSON image object.')
        try:raw=base64.b64decode(data.get('data',''),validate=True)
        except (ValueError,TypeError):raise ValueError('Invalid base64 image.')
        png=normalize(raw)
        provider=data.get('provider','local')
        name=uuid.uuid4().hex+'.png'
        (inbox(media_work,provider)/name).write_bytes(png)
        return jsonify(name=name,provider=provider),201

    @app.get('/api/jobs')
    def listing():
        values=[]
        for path in jobs.glob('*/status.json'):
            try:values.append(json.loads(path.read_text()))
            except (ValueError,OSError):continue
        def created_time(job):
            try:return datetime.fromisoformat(job['created'].replace('Z','+00:00')).timestamp()
            except (ValueError,KeyError):return 0
        return jsonify(jobs=sorted(values,key=created_time,reverse=True)[:100])

    @app.post('/api/jobs')
    def create():
        data=request.get_json(silent=True)
        p=parameters(data)
        if p['engine']=='grok':
            from .image_rungs import grok_ready
            if not grok_ready():return jsonify(error='Grok requires XAI_API_KEY in this standalone server environment.'),409
        if p['engine']=='stage' and not caps.get('stage_cpu'):
            return jsonify(error='STAGE CPU is unavailable: '+caps.get('reason','software check failed')),409
        if p['planner']=='offline':p=plan(p)
        else:p['needs_planning']=True
        key=uuid.uuid4().hex[:12];job=jobs/key;job.mkdir()
        if p['engine'] in ('image','imagebot','koda'):
            from .image_rungs import snapshot
            snapshot(media_work,job,p)
        created=datetime.now(timezone.utc).isoformat()
        write_json(job/'plan.json',p)
        write_json(job/'status.json',{'id':key,'prompt':p['prompt'],'engine':p['engine'],'status':'queued','phase':'queued',
                    'created':created,'updated':created,'duration':p['duration'],'fps':p['fps'],
                    'width':p['width'],'height':p['height'],'error':None})
        log(job,'Checkpoint saved: prompt and parameters. '+('DeepSeek interpretation queued; CPU rendering follows validation.' if p.get('needs_planning') else 'Offline plan ready.'))
        submit(job)
        return jsonify(id=key),202

    @app.get('/api/jobs/<key>')
    def detail(key):
        job=folder(key)
        with lock:s=json.loads((job/'status.json').read_text())
        s['log']=(job/'log.txt').read_text(encoding='utf-8',errors='replace')[-16000:] if (job/'log.txt').exists() else ''
        s['plan']=json.loads((job/'plan.json').read_text())
        receipt=job/'source_receipt.json'
        if receipt.is_file():s['source']=json.loads(receipt.read_text())
        progress=job/'render-progress.json'
        if progress.exists():
            try:s['progress']=json.loads(progress.read_text())
            except ValueError:pass
        if s['status']=='done':
            s['video_url']=f'/api/jobs/{key}/video'
            s['verification']=json.loads((job/'verification.json').read_text())
        return jsonify(s)

    @app.post('/api/jobs/<key>/resume')
    def resume(key):
        job=folder(key)
        with lock:
            s=json.loads((job/'status.json').read_text())
            if s['status'] not in ('failed','interrupted'):return jsonify(error='Only failed or interrupted jobs can resume.'),409
            p=json.loads((job/'plan.json').read_text())
            if p['engine']=='stage' and not caps.get('stage_cpu'):return jsonify(error='STAGE CPU is unavailable.'),409
            update(job,status='queued',phase='queued',error=None)
        log(job,'Resume requested: reusing the saved plan and any completed STAGE frames.')
        submit(job)
        return jsonify(id=key),202

    @app.get('/api/jobs/<key>/video')
    def video(key):
        job=folder(key)
        if json.loads((job/'status.json').read_text())['status']!='done':return jsonify(error='Video is not verified yet.'),409
        return send_file(job/'video.mp4',mimetype='video/mp4',as_attachment=request.args.get('download')=='1',download_name=f'cpu-prompt-{key}.mp4',conditional=True)

    app.extensions['cpu_executor']=executor
    return app

def main():
    # Probe only this port, never terminate or reconnect to an existing listener.
    check=socket.socket()
    try:check.bind((CONFIG['host'],CONFIG['port']))
    except OSError as e:raise SystemExit(f'Pinned port {CONFIG["port"]} is occupied. Existing services were left alone. {e}')
    finally:check.close()
    app=create_app()
    server=make_server(CONFIG['host'],CONFIG['port'],app,threaded=True)
    write_json(WORK/'server.json',{'pid':os.getpid(),'host':CONFIG['host'],'port':CONFIG['port']})
    print(f'CPU Prompt Studio: http://{CONFIG["host"]}:{CONFIG["port"]}',flush=True)
    try:server.serve_forever()
    finally:server.server_close()

if __name__=='__main__':main()
