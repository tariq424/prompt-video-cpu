// physics_react rung (owner 2026-12-04): real Rapier physics (collisions, gravity, shattering, toppling, bouncing) rendered
// headless as its OWN .mp4, which the timeline then slots like any clip (a Meta clip, an Atlas plate). Styled by the six
// STAGE looks; the beat's Asset Bible picture, when given, is printed across the wall/tower so the picture itself breaks.
// Determinism: Remotion renders frames in parallel tabs and out of order, so each tab simulates the WHOLE clip once at a
// fixed step (Rapier's deterministic build: same inputs -> same numbers) and every frame reads its cached transforms.
// The 3D canvas mounts only once that cache exists (@remotion/three redraws per frame change; late bodies were never painted).
import React, { useEffect, useLayoutEffect, useMemo, useState } from "react";
import { useThree } from "@react-three/fiber";
import { AbsoluteFill, continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import * as THREE from "three";
import RAPIER from "@dimforge/rapier3d-compat";

export type PhysicsScene = "shatter" | "collapse" | "dominoes" | "debris";
export type PhysicsLook = "glass" | "paper" | "blueprint" | "clay" | "neon" | "model";
export type PhysicsProps = { scene: PhysicsScene; look: PhysicsLook; secs: number; w?: number; h?: number; seed?: number; picture?: string };

const SUB = 4;          // physics sub-steps per video frame (1/120 s at 30 fps)
const EVENT = 0.45;     // seconds: the impact / push / drop starts almost at once, so the beat shows the action, not a wait

type Look = { bg: [string, string]; floor: string; floorRough: number; floorMetal: number; pieces: string[]; accent: string;
              emissive?: number; key: string; keyI: number; fill: string; hemi: [string, string, number]; grid?: string; glass?: boolean };
export const LOOKS: Record<PhysicsLook, Look> = {
  glass:     { bg: ["#1d2c44", "#070b14"], floor: "#0e1624", floorRough: 0.15, floorMetal: 0.6, pieces: ["#a9d2ff", "#8cc0f5", "#c4e1ff"], accent: "#49d2ff",
               key: "#e4f1ff", keyI: 2.0, fill: "#3a8dff", hemi: ["#bcd6ff", "#0a0f18", 0.5], glass: true },
  paper:     { bg: ["#4a3523", "#1a120b"], floor: "#6b4a2e", floorRough: 0.85, floorMetal: 0, pieces: ["#efe6d2", "#e4d6b9", "#f6efe0", "#d9c7a4"], accent: "#d9472b",
               key: "#fff0d8", keyI: 2.3, fill: "#ffb36b", hemi: ["#fff3df", "#3b2a1c", 0.6] },
  blueprint: { bg: ["#123a66", "#071a31"], floor: "#0c2f55", floorRough: 0.9, floorMetal: 0, pieces: ["#dbe9ff", "#c8dcfa", "#eef5ff"], accent: "#ffd34a",
               key: "#eaf3ff", keyI: 1.8, fill: "#6fb1ff", hemi: ["#d6e8ff", "#0a2140", 0.7], grid: "#5d8fc9" },
  clay:      { bg: ["#cfe3ef", "#8fb2c8"], floor: "#eadcc4", floorRough: 1, floorMetal: 0, pieces: ["#f2a07b", "#f6d27a", "#9ccfa4", "#8fb8e8", "#e9a6c9"], accent: "#e8574a",
               key: "#fffaf0", keyI: 2.2, fill: "#bfe0ff", hemi: ["#ffffff", "#c9b89a", 0.9] },
  neon:      { bg: ["#170a2c", "#03020a"], floor: "#08050f", floorRough: 0.2, floorMetal: 0.7, pieces: ["#ff2bd6", "#2bf0ff", "#8a5bff"], accent: "#fff36b",
               emissive: 1.3, key: "#b9a8ff", keyI: 0.8, fill: "#ff2bd6", hemi: ["#5a3cff", "#05030a", 0.35] },
  model:     { bg: ["#f6f6f3", "#d6d7d2"], floor: "#f1f1ee", floorRough: 0.95, floorMetal: 0, pieces: ["#d9dad4", "#c6c8c1", "#e6e6e1", "#b9bbb4"], accent: "#8f918a",
               key: "#ffffff", keyI: 2.4, fill: "#dfe8ff", hemi: ["#ffffff", "#bdbdb6", 0.9] },
};

// color: index into look.pieces, -1 = the accent; uv = this piece's slice of the picture [u, v, width, height]
type Body = { kind: "ball" | "box"; size: number[]; color: number; uv?: [number, number, number, number] };
type Sim = { bodies: Body[]; frames: Float32Array[]; cam: { r: number; y: number; look: [number, number, number] } };

const rnd = (s: number) => { const x = Math.sin(s * 9301 + 49297) * 233280; return x - Math.floor(x); };

export function simulate(R: typeof RAPIER, scene: PhysicsScene, nFrames: number, fps: number, seed = 1): Sim {
  const w = new R.World({ x: 0, y: -9.81, z: 0 });
  w.timestep = 1 / (fps * SUB);
  w.createCollider(R.ColliderDesc.cuboid(30, 0.1, 30).setTranslation(0, -0.1, 0).setFriction(0.8));
  const bodies: Body[] = [], rbs: RAPIER.RigidBody[] = [];
  type BoxOpt = { rest?: number; dens?: number; rot?: number[]; uv?: Body["uv"] };
  const box = (x: number, y: number, z: number, hx: number, hy: number, hz: number, color: number, opt: BoxOpt = {}) => {
    const d = R.RigidBodyDesc.dynamic().setTranslation(x, y, z).setCanSleep(true);
    if (opt.rot) { const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(opt.rot[0], opt.rot[1], opt.rot[2])); d.setRotation({ x: q.x, y: q.y, z: q.z, w: q.w }); }
    const rb = w.createRigidBody(d);
    w.createCollider(R.ColliderDesc.cuboid(hx, hy, hz).setDensity(opt.dens ?? 1.2).setFriction(0.7).setRestitution(opt.rest ?? 0.15), rb);
    rbs.push(rb); bodies.push({ kind: "box", size: [hx * 2, hy * 2, hz * 2], color, uv: opt.uv }); return rb;
  };
  const ball = (x: number, y: number, z: number, r: number, color = -1, opt: { dens?: number; rest?: number; hold?: boolean } = {}) => {
    const d = R.RigidBodyDesc.dynamic().setTranslation(x, y, z).setCcdEnabled(true);
    if (opt.hold) d.setGravityScale(0);
    const rb = w.createRigidBody(d);
    w.createCollider(R.ColliderDesc.ball(r).setDensity(opt.dens ?? 9).setRestitution(opt.rest ?? 0.35).setFriction(0.5), rb);
    rbs.push(rb); bodies.push({ kind: "ball", size: [r], color }); return rb;
  };
  let act: (() => void) | null = null;
  let cam: Sim["cam"] = { r: 6.2, y: 1.5, look: [0, 0.6, 0] };
  const j = (k: number) => rnd(seed * 31 + k) - 0.5;   // small per-line variation, deterministic

  if (scene === "shatter") {           // a heavy ball smashes through a brick wall
    const C = 8, Rw = 7, B = 0.28, W = C * B * 1.02 + B / 2, H = Rw * B * 0.5;
    for (let r = 0; r < Rw; r++) for (let c = 0; c < C; c++) {
      const off = r % 2 ? B / 2 : 0, x = (c - (C - 1) / 2) * B * 1.02 + off, y = B / 4 + r * B * 0.5 * 1.001 + 0.0005;
      box(x, y, 0, B / 2, B / 4, B / 3, (r * 3 + c) % 4, { uv: [(x - B / 2 + W / 2) / W, (y - B / 4) / H, B / W, (B / 2) / H] });
    }
    const b = ball(0.15 + j(1) * 0.4, 0.9, 6, 0.32, -1, { hold: true });
    act = () => { b.setGravityScale(1, true); b.setLinvel({ x: j(2) * 1.5, y: 1.0, z: -15 }, true); b.setAngvel({ x: -8, y: 0, z: 0 }, true); };
  } else if (scene === "collapse") {   // a tower of blocks is knocked out at the base and comes down
    const Lv = 12, s = 0.3, W = 2 * s * 1.02 + s, H = Lv * s;
    for (let l = 0; l < Lv; l++) for (let k = 0; k < 3; k++) {
      const along = (k - 1) * s * 1.02, y = s / 2 + l * s * 1.001 + 0.0005;
      if (l % 2 === 0) box(along, y, 0, s / 2, s / 2, s * 1.5, k, { uv: [(along - s / 2 + W / 2) / W, (y - s / 2) / H, s / W, s / H] });
      else box(0, y, along, s * 1.5, s / 2, s / 2, k, { uv: [0, (y - s / 2) / H, 1, s / H] });
    }
    // the ball strikes at mid-height, so the tower breaks and its top comes down (a low hit only tipped it over whole)
    const b = ball(-5, 1.35, 0.2 + j(3) * 0.2, 0.36, -1, { hold: true, dens: 14 });
    act = () => { b.setGravityScale(1, true); b.setLinvel({ x: 17, y: 0.8, z: 0 }, true); };
    cam = { r: 9.6, y: 2.6, look: [0.6, 1.5, 0] };
  } else if (scene === "dominoes") {   // a row of slabs topples one after another
    const N = 20, row: RAPIER.RigidBody[] = [];
    for (let i = 0; i < N; i++) {
      const t = i / (N - 1), x = -3.2 + t * 6.4, z = Math.sin(t * Math.PI) * -1.2;
      const a = Math.atan2((-1.2 * Math.PI * Math.cos(t * Math.PI)) / 6.4, 1);
      row.push(box(x, 0.45, z, 0.04, 0.45, 0.22, i % 3, { dens: 2, rot: [0, -a, 0] }));
    }
    act = () => row[0].setAngvel({ x: 0, y: 0, z: -3.2 }, true);
    cam = { r: 7.4, y: 2.4, look: [0, 0.3, -0.5] };
  } else {                             // debris: a rain of pieces drops and bounces, piling up
    const held: RAPIER.RigidBody[] = [];
    for (let i = 0; i < 46; i++) {
      const x = j(10 + i) * 3.4, z = j(60 + i) * 2.4, y = 2.5 + rnd(seed + i * 7) * 4.5;
      const rb = i % 5 === 4
        ? ball(x, y, z, 0.12 + rnd(i) * 0.1, i % 3, { dens: 2, rest: 0.55, hold: true })
        : box(x, y, z, 0.08 + rnd(i * 3) * 0.14, 0.06 + rnd(i * 5) * 0.1, 0.08 + rnd(i * 7) * 0.12, i % 4, { rest: 0.4, rot: [j(i), j(i + 1) * 3, j(i + 2)] });
      rb.setGravityScale(0, true);
      held.push(rb);
    }
    act = () => held.forEach((rb, i) => { rb.setGravityScale(1, true); rb.setAngvel({ x: j(i + 200) * 6, y: j(i + 300) * 6, z: j(i + 400) * 6 }, true); });
    cam = { r: 7, y: 2.6, look: [0, 0.8, 0] };
  }
  const frames: Float32Array[] = [];
  const snap = () => {
    const a = new Float32Array(rbs.length * 7);
    rbs.forEach((b, i) => { const t = b.translation(), q = b.rotation(); a.set([t.x, t.y, t.z, q.x, q.y, q.z, q.w], i * 7); });
    frames.push(a);
  };
  const AT = Math.round(EVENT * fps);
  for (let f = 0; f < nFrames; f++) {
    snap();
    if (f === AT && act) act();
    for (let s = 0; s < SUB; s++) w.step();
  }
  w.free();
  return { bodies, frames, cam };
}

const cache: Record<string, Sim> = {};
const useSim = (key: string, make: () => Sim) => {
  const [sim, setSim] = useState<Sim | null>(cache[key] || null);
  const [h] = useState(() => (cache[key] ? null : delayRender("Rapier simulation", { timeoutInMilliseconds: 120000 })));
  useEffect(() => {
    if (cache[key]) return;
    RAPIER.init().then(() => { cache[key] = make(); setSim(cache[key]); });
  }, []);
  useEffect(() => { if (sim && h !== null) continueRender(h); }, [sim]);
  return sim;
};
const usePicture = (src?: string) => {
  const [tex, setTex] = useState<THREE.Texture | null>(null);
  const [h] = useState(() => (src ? delayRender("physics picture", { timeoutInMilliseconds: 120000 }) : null));
  useEffect(() => {
    if (!src) return;
    new THREE.TextureLoader().load(src, (t) => { t.colorSpace = THREE.SRGBColorSpace; setTex(t); if (h !== null) continueRender(h); },
      undefined, () => { if (h !== null) continueRender(h); });   // a missing picture: the look's own colours
  }, []);
  return tex;
};

const Cam: React.FC<{ c: Sim["cam"] }> = ({ c }) => {
  const f = useCurrentFrame(); const { durationInFrames, width, height } = useVideoConfig(); const { camera } = useThree();
  useLayoutEffect(() => {
    const u = f / durationInFrames, a = -0.55 + u * 0.7, r = (c.r - u * 1.2) * (height > width ? 1.6 : 1);   // a slow arc in
    camera.position.set(Math.sin(a) * r, c.y + u * 0.5, Math.cos(a) * r); camera.lookAt(c.look[0], c.look[1], c.look[2]); camera.updateProjectionMatrix();
  }, [f, camera, durationInFrames]);
  return null;
};

const Bodies: React.FC<{ sim: Sim; L: Look; tex: THREE.Texture | null }> = ({ sim, L, tex }) => {
  const f = Math.min(useCurrentFrame(), sim.frames.length - 1); const a = sim.frames[f];
  const mats = useMemo(() => sim.bodies.map((b) => {
    const col = b.color < 0 ? L.accent : L.pieces[b.color % L.pieces.length];
    if (tex && b.uv) {   // this piece's slice of the picture
      const t = tex.clone(); t.repeat.set(b.uv[2], b.uv[3]); t.offset.set(b.uv[0], b.uv[1]); t.needsUpdate = true;
      return new THREE.MeshStandardMaterial({ map: t, roughness: 0.7 });
    }
    if (b.color < 0) return new THREE.MeshStandardMaterial({ color: col, roughness: 0.25, metalness: 0.3, emissive: col, emissiveIntensity: 0.25 });
    return new THREE.MeshStandardMaterial({ color: col, roughness: L.glass ? 0.08 : 0.8, metalness: L.glass ? 0.1 : 0,
      transparent: !!L.glass, opacity: L.glass ? 0.82 : 1, emissive: L.emissive ? col : "#000000", emissiveIntensity: L.emissive || 0 });
  }), [sim, L, tex]);
  return <>{sim.bodies.map((b, i) => (
    <mesh key={i} castShadow receiveShadow material={mats[i]} position={[a[i * 7], a[i * 7 + 1], a[i * 7 + 2]]}
          quaternion={[a[i * 7 + 3], a[i * 7 + 4], a[i * 7 + 5], a[i * 7 + 6]] as any}>
      {b.kind === "ball" ? <sphereGeometry args={[b.size[0], 32, 24]} /> : <boxGeometry args={b.size as [number, number, number]} />}
    </mesh>))}</>;
};

export const PhysicsReact: React.FC<PhysicsProps> = ({ scene, look, seed = 1, picture }) => {
  const { width, height, fps, durationInFrames } = useVideoConfig();
  const L = LOOKS[look] || LOOKS.glass;
  const sim = useSim(`${scene}:${seed}:${durationInFrames}:${fps}`, () => simulate(RAPIER, scene, durationInFrames, fps, seed));
  const tex = usePicture(picture ? (/^(https?:|data:)/.test(picture) ? picture : staticFile(picture)) : undefined);
  return (
    <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% 35%, ${L.bg[0]} 0%, ${L.bg[1]} 75%)` }}>
      {sim ? (
        <ThreeCanvas width={width} height={height} shadows gl={{ antialias: true, preserveDrawingBuffer: true }} camera={{ fov: 35, near: 0.1, far: 100 }}>
          <Cam c={sim.cam} />
          <fog attach="fog" args={[L.bg[1], 10, 24]} />
          <hemisphereLight args={L.hemi} />
          <directionalLight castShadow position={[4, 7, 5]} intensity={L.keyI} color={L.key} shadow-mapSize={[2048, 2048]}
            shadow-camera-left={-6} shadow-camera-right={6} shadow-camera-top={6} shadow-camera-bottom={-6} shadow-bias={-0.0004} />
          <pointLight position={[-3, 2.5, 3]} intensity={6} color={L.fill} />
          <mesh receiveShadow rotation={[-Math.PI / 2, 0, 0]}>
            <planeGeometry args={[60, 60]} />
            <meshStandardMaterial color={L.floor} roughness={L.floorRough} metalness={L.floorMetal} />
          </mesh>
          {L.grid ? <gridHelper args={[30, 60, L.grid, L.grid]} position={[0, 0.002, 0]} /> : null}
          <Bodies sim={sim} L={L} tex={tex} />
        </ThreeCanvas>
      ) : null}
    </AbsoluteFill>
  );
};
