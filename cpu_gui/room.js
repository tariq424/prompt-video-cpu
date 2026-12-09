// A new isolated STAGE room adapter, using the inherited K rendering runtime.
// Room geometry is architectural; no labelled stand-in props are invented.
(function(){
const C=window.CPU_PLAN, T=window.THREE;
registerStyle({id:'cpu-room',duration:C.duration,fonts:[],render:{background:'#171d25',fov:55,tone:'neutral',exposure:1.1,bloom:0,shadows:false},
build(S){
 const {scene,camera}=S, room=C.room;
 const mat=(color)=>new T.MeshStandardMaterial({color,roughness:.92});
 const stone=mat(room.stone?'#a69d89':'#aab8c6'), wall=mat(room.stone?'#b8ad95':'#c0cbd4');
 const add=(name,geo,m,x,y,z)=>{const o=new T.Mesh(geo,m);o.name=name;o.position.set(x,y,z);scene.add(o);return o};
 for(let x=0;x<8;x++)for(let z=0;z<8;z++){
   const m=stone.clone();m.color.multiplyScalar(.88+((x*7+z*3)%9)*.018);
   add(`floor_tile_${x}_${z}`,new T.BoxGeometry(.98,.12,.98),m,x-3.5,-.06,z-4.5);
 }
 add('left_wall',new T.BoxGeometry(.15,3.6,8),wall,-4.1,1.8,-1);
 add('right_wall',new T.BoxGeometry(.15,3.6,8),wall,4.1,1.8,-1);
 if(room.door){
   add('door_left_wall',new T.BoxGeometry(3.1,3.6,.15),wall,-2.55,1.8,-5);
   add('door_right_wall',new T.BoxGeometry(3.1,3.6,.15),wall,2.55,1.8,-5);
   add('door_lintel',new T.BoxGeometry(2,1,.24),wall,0,3.1,-5);
 }else add('back_wall',new T.BoxGeometry(8.3,3.6,.15),wall,0,1.8,-5);
 if(room.window){
   const glass=new T.MeshBasicMaterial({color:'#edeee1'});
   add('window_recess',new T.BoxGeometry(1.6,1.6,.16),mat('#4b5862'),1.8,2,-4.86);
   add('window_glass',new T.BoxGeometry(1.3,1.3,.18),glass,1.8,2,-4.75);
 }
 if(room.columns)for(const x of [-2.8,2.8])for(const z of [-2.7,.7]){
   add('stone_column',new T.CylinderGeometry(.28,.34,3.2,16),stone,x,1.6,z);
   add('column_base',new T.BoxGeometry(.8,.2,.8),stone,x,.1,z);
   add('column_capital',new T.BoxGeometry(.8,.2,.8),stone,x,3.15,z);
 }
 scene.add(new T.HemisphereLight('#d7e6ff','#675643',2));
 const key=new T.DirectionalLight(room.warm?'#ffe1a1':'#ffffff',3);key.position.set(-2,6,3);scene.add(key);
 camera.userData.aperture=0;
 return {update(t){const u=Math.max(0,Math.min(1,t/C.duration));
   if(C.camera==='orbit')camera.position.set(Math.sin((u-.5)*.4)*2,2.2,3.8);
   else if(C.camera==='crane')camera.position.set(.5,1.4+u*1.8,3.5);
   else if(C.camera==='track')camera.position.set(-.7+u*1.4,2.2,3.5);
   else camera.position.set(.5,2.2,4.6-u*1.6);
   camera.lookAt(0,1,-2.1);camera.userData.focus=camera.position.length();
 }};
}});
})();
