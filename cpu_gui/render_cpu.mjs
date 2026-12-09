// Adapted from STAGE tools/render.mjs. Local CPU-only launcher; no NPM dependencies.
import fs from 'node:fs';import path from 'node:path';import http from 'node:http';
import {spawn} from 'node:child_process';import {fileURLToPath} from 'node:url';
const HERE=path.dirname(fileURLToPath(import.meta.url)),ROOT=path.dirname(HERE),KIT=path.join(ROOT,'app/studio/stage_kit');
const config=path.resolve(process.argv[2]),C=JSON.parse(fs.readFileSync(config,'utf8')),JOB=path.dirname(config);
if(!JOB.startsWith(path.join(ROOT,'cpu_workspace')+path.sep))throw Error('Job must be in this fork workspace');
const chromePath=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(fs.existsSync);
if(!chromePath)throw Error('Chrome or Edge is required for software rendering');
const serve=(base,rel)=>{const p=path.resolve(base,rel);if(!p.startsWith(base+path.sep)||!fs.existsSync(p)||!fs.statSync(p).isFile())return null;return p};
const server=http.createServer((req,res)=>{
 const url=new URL(req.url,'http://localhost');let p;
 if(url.pathname==='/')p=path.join(HERE,'player.html');
 else if(url.pathname.startsWith('/kit/'))p=serve(KIT,url.pathname.slice(5));
 else if(url.pathname.startsWith('/vendor/'))p=serve(path.join(HERE,'vendor'),url.pathname.slice(8));
 else if(url.pathname==='/job/render.json')p=config;
 else if(url.pathname==='/job/scene.js')p=path.join(JOB,'scene.js');
 if(!p){res.writeHead(404);return res.end()}
 res.setHeader('Content-Type',p.endsWith('.html')?'text/html':p.endsWith('.json')?'application/json':'text/javascript');fs.createReadStream(p).pipe(res);
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
// Never reuse DevToolsActivePort from a previous render or interrupted run.
// Each process owns a new profile; frame checkpoints live outside the profile.
const profile=fs.mkdtempSync(path.join(JOB,'chrome-'));
const flags=['--headless=new','--remote-debugging-port=0',`--user-data-dir=${profile}`,'--no-first-run','--no-default-browser-check',
 '--disable-gpu','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-webgpu','--disable-features=Vulkan',
 '--disable-accelerated-video-decode','--disable-accelerated-2d-canvas','--disable-background-networking','--mute-audio','--hide-scrollbars',
 `http://127.0.0.1:${server.address().port}/`];
const chrome=spawn(chromePath,flags,{stdio:'ignore',windowsHide:true});
let ws,ff;const sleep=ms=>new Promise(r=>setTimeout(r,ms));
try{
 let port;for(let i=0;i<100;i++){try{port=Number(fs.readFileSync(path.join(profile,'DevToolsActivePort'),'utf8').split('\n')[0]);if(port)break}catch{}await sleep(100)}
 if(!port)throw Error('Software Chrome did not start');
 let target;for(let i=0;i<100;i++){try{target=(await(await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(x=>x.url.startsWith(`http://127.0.0.1:${server.address().port}/`));if(target)break}catch{}await sleep(100)}
 if(!target)throw Error('Software render page did not open');
 ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});
 let id=0;const pending=new Map();ws.onmessage=e=>{const m=JSON.parse(e.data);if(pending.has(m.id)){const p=pending.get(m.id);clearTimeout(p.timer);pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}};
 const send=(method,params)=>new Promise((resolve,reject)=>{const n=++id;const timer=setTimeout(()=>{pending.delete(n);reject(Error(`CDP timeout: ${method}`))},60000);pending.set(n,{resolve,reject,timer});ws.send(JSON.stringify({id:n,method,params}))});
 const evaluate=async expression=>{const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result?.value};
 let ready=false;for(let i=0;i<300;i++){if(await evaluate('window.READY===true')){ready=true;break}await sleep(100)}
 if(!ready)throw Error('STAGE did not initialize in software mode');
 const renderer=await evaluate('window.CPU_RENDERER');
 if(!/SwiftShader/i.test(renderer||''))throw Error(`Refusing non-CPU renderer: ${renderer}`);
 console.log('CPU_RENDERER '+renderer);
 fs.writeFileSync(path.join(JOB,'renderer.json'),JSON.stringify({renderer,hardware_gpu:false,flags,meshes:await evaluate('window.SCENE_MESHES')},null,2));
 const frames=path.join(JOB,'frames');fs.mkdirSync(frames,{recursive:true});
 const count=C.probe?1:Math.round(C.duration*C.fps);
 for(let i=0;i<count;i++){
   const frame=path.join(frames,`${String(i).padStart(5,'0')}.jpg`);
   if(!fs.existsSync(frame)){
     const image=await evaluate(`window.renderCPU(${i/C.fps})`);fs.writeFileSync(frame,Buffer.from(image.split(',')[1],'base64'));
   }
   if(i===0||i%6===0||i===count-1){fs.writeFileSync(path.join(JOB,'render-progress.json'),JSON.stringify({frame:i+1,total:count}));console.log(`FRAME ${i+1}/${count}`)}
 }
 if(!C.probe){
   ff=spawn('ffmpeg',['-y','-v','error','-threads','3','-framerate',String(C.fps),'-i',path.join(frames,'%05d.jpg'),'-frames:v',String(count),'-c:v','libx264','-threads','3','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',path.join(JOB,'video.mp4')],{stdio:['ignore','inherit','inherit'],windowsHide:true});
   await new Promise((r,j)=>{ff.on('error',j);ff.on('exit',c=>c===0?r():j(Error('CPU encoder exited '+c)))})
 }
 console.log('CPU_RENDER_DONE');
}finally{
 if(ff?.exitCode===null)ff.kill();
 if(ws?.readyState===1){try{ws.send(JSON.stringify({id:999999,method:'Browser.close'}));await sleep(200)}catch{}}
 ws?.close();if(chrome.exitCode===null)chrome.kill();server.close();
}
