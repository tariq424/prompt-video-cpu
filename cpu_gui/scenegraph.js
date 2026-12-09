// Data-only scene graph, constructed by trusted code; no AI-written code executes.
(function(){const C=window.CPU_PLAN,G=C.scenegraph,T=window.THREE;
registerStyle({id:'deepseek-scene',duration:C.duration,fonts:[],render:{background:G.background,fov:42,tone:'neutral',exposure:1.1,shadows:false,bloom:0},
build(S){const {scene,camera}=S,groups=new Map(),materials=new Map();
for(const g of G.groups){const o=new T.Group();o.name=g.name;o.position.fromArray(g.position);o.rotation.set(...g.rotation);o.scale.fromArray(g.scale);groups.set(g.id,o)}
for(const g of G.groups)(g.parent?groups.get(g.parent):scene).add(groups.get(g.id));
const meshes=[];
for(const m of G.meshes){let geometry;
 if(m.shape==='box')geometry=new T.BoxGeometry(1,1,1);
 else if(m.shape==='sphere')geometry=new T.SphereGeometry(.5,16,10);
 else if(m.shape==='cylinder')geometry=new T.CylinderGeometry(.5,.5,1,16);
 else if(m.shape==='cone')geometry=new T.ConeGeometry(.5,1,16);
 else geometry=new T.TorusGeometry(.35,.15,8,20);
 if(!materials.has(m.color))materials.set(m.color,new T.MeshStandardMaterial({color:m.color,roughness:.78}));
 const mesh=new T.Mesh(geometry,materials.get(m.color));mesh.name=m.name;mesh.position.fromArray(m.position);mesh.rotation.set(...m.rotation);mesh.scale.fromArray(m.size);groups.get(m.group).add(mesh);meshes.push({mesh,role:m.role});
}
scene.add(new T.HemisphereLight('#e4efff','#544b40',2));
const light=new T.DirectionalLight('#fff3dd',3);light.position.set(4,7,6);scene.add(light);
scene.updateMatrixWorld(true);
const box=new T.Box3();for(const m of meshes)if(m.role==='subject')box.union(new T.Box3().setFromObject(m.mesh));
const center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3());
if(box.isEmpty()||size.length()>50||size.length()<.05)throw Error('Scene bounds are empty or excessive');
const direction=new T.Vector3(...G.camera.position).sub(new T.Vector3(...G.camera.target)).normalize();
const aspect=C.width/C.height,vertical=camera.fov*Math.PI/180,horizontal=2*Math.atan(Math.tan(vertical/2)*aspect);
const radius=size.length()/2;let travel=0;
for(const g of G.groups)if(g.animation.kind==='translate')travel=Math.max(travel,new T.Vector3(...g.animation.end).length());
const distance=(radius+travel)/Math.sin(Math.min(vertical,horizontal)/2)*1.25;
camera.near=.05;camera.far=Math.max(200,distance*5);camera.updateProjectionMatrix();camera.userData.aperture=0;
return {update(t){const u=Math.max(0,Math.min(1,t/C.duration));
 for(const g of G.groups){const o=groups.get(g.id),a=g.animation;o.position.fromArray(g.position);o.rotation.set(...g.rotation);o.scale.fromArray(g.scale);const wave=Math.sin(u*Math.PI*2*a.cycles);
  if(a.kind==='rotate')o.rotation[a.axis]+=a.amplitude*u;
  else if(a.kind==='swing')o.rotation[a.axis]+=a.amplitude*wave;
  else if(a.kind==='bob')o.position[a.axis]+=a.amplitude*wave;
  else if(a.kind==='translate')o.position.addScaledVector(new T.Vector3(...a.end),u);
  else if(a.kind==='pulse')o.scale.multiplyScalar(Math.max(.3,1+a.amplitude*wave));
 }
 const d=direction.clone(),move=G.camera.move,amount=G.camera.amount;
 if(move==='orbit')d.applyAxisAngle(new T.Vector3(0,1,0),(u-.5)*amount);
 camera.position.copy(center).addScaledVector(d,distance*(move==='dolly'?1.08-u*Math.min(amount,.2):1));
 if(move==='track')camera.position.x+=(u-.5)*amount;
 if(move==='crane')camera.position.y+=(u-.5)*amount;
 camera.lookAt(center);camera.userData.focus=camera.position.distanceTo(center);
}};
}});
})();
