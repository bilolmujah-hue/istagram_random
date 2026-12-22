import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { loadFace, paintFace, toneOf } from "../lib/faces";
import { sound } from "../lib/sound";
import { getStage, MAX_BALLS as MAX, onDrop, place, SHOW, useStage, type Face } from "../lib/stage";
import { insets } from "../lib/tg";

/** Shar radiusi (baraban radiusi 1): ko'p bo'lsa kichrayadi, umumiy hajm bir xil qoladi. */
const radiusFor = (count: number) => 0.175 * Math.min(1, Math.cbrt(32 / count));
const COLS = 8, ROWS = 10, CELL = 256, HALF = CELL / 2; // hamma sharning rasmi bitta teksturada: bitta chizish buyrug'i
const PLAIN = ["#ffb726", "#26d0ce", "#f2f5ff", "#3d63f0"];
const HERO = 0.6;
const rand = (a: number, b: number) => a + Math.random() * (b - a);
const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
const smooth = (x: number) => { const k = clamp01(x); return k * k * (3 - 2 * k); };

class Atlas {
  canvas = document.createElement("canvas");
  g: CanvasRenderingContext2D;
  texture: THREE.CanvasTexture;
  owner: string[] = [];
  dirty = false;
  constructor() {
    this.canvas.width = COLS * CELL;
    this.canvas.height = ROWS * HALF;
    this.g = this.canvas.getContext("2d")!;
    this.texture = new THREE.CanvasTexture(this.canvas);
    this.texture.colorSpace = THREE.SRGBColorSpace;
    this.texture.anisotropy = 4;
    for (let i = 0; i < MAX; i++) this.plain(i);
  }
  private base(i: number, color: string) {
    const x = (i % COLS) * CELL, y = Math.floor(i / COLS) * HALF;
    this.g.fillStyle = color;
    this.g.fillRect(x, y, CELL, HALF);
    this.dirty = true;
    return { x, y };
  }
  plain(i: number) {
    const color = PLAIN[i % 4];
    this.owner[i] = "";
    const { x, y } = this.base(i, color);
    for (const dx of [64, 192]) {
      this.g.fillStyle = color === "#f2f5ff" ? "#0a1240" : "#f7f9ff";
      this.g.beginPath(); this.g.arc(x + dx, y + 64, 26, 0, 7); this.g.fill();
      this.g.fillStyle = color === "#f2f5ff" ? "#f7f9ff" : "#0a1240";
      this.g.font = "700 36px Onest Variable, sans-serif"; this.g.textAlign = "center"; this.g.textBaseline = "middle";
      this.g.fillText("@", x + dx, y + 63);
    }
  }
  face(i: number, face: Face) {
    if (this.owner[i] === face.username) return;
    this.owner[i] = face.username;
    const paint = (image: HTMLImageElement | null) => {
      const { x, y } = this.base(i, toneOf(face.username));
      for (const dx of [64, 192]) paintFace(this.g, face, image, x + dx, y + 64, 45);
    };
    paint(null);
    void loadFace(face.avatar).then((image) => image && this.owner[i] === face.username && paint(image));
  }
}

function ballMaterial(texture: THREE.Texture) {
  const m = new THREE.MeshPhysicalMaterial({ map: texture, roughness: 0.28, clearcoat: 1, clearcoatRoughness: 0.08 });
  m.onBeforeCompile = (shader) => {
    shader.vertexShader = `attribute vec2 cell;\n${shader.vertexShader}`.replace(
      "#include <uv_vertex>",
      `#include <uv_vertex>\n vMapUv = (cell + clamp(uv, .012, .988)) / vec2(${COLS}., ${ROWS}.);`,
    );
  };
  return m;
}

type Ball = { p: THREE.Vector3; v: THREE.Vector3; q: THREE.Quaternion; scale: number; alive: boolean };

function Machine({ onSlow }: { onSlow: () => void }) {
  const { gl, scene, viewport, size, camera } = useThree();
  const root = useRef<THREE.Group>(null!);
  const front = useRef<THREE.Group>(null!);
  const ring = useRef<THREE.Group>(null!);
  const mesh = useRef<THREE.InstancedMesh>(null!);
  const tube = useRef<THREE.Group>(null!);
  const hero = useRef<THREE.Group>(null!);
  const halves = useRef<(THREE.Mesh | null)[]>([]);
  const disc = useRef<THREE.Group>(null!);
  const rays = useRef<THREE.Mesh>(null!);
  const flash = useRef<THREE.PointLight>(null!);
  const s = useRef({ radius: 0.17, key: "", next: 0, spin: 2.2, zoom: 1, ready: false, open: 0, exitFrom: new THREE.Vector3(), exiting: false, winner: "" });
  const perf = useRef({ frames: 0, time: 0, checks: 0 });
  const tmp = useMemo(() => ({ d: new THREE.Vector3(), q: new THREE.Quaternion(), a: new THREE.Vector3(), m: new THREE.Matrix4(), s: new THREE.Vector3() }), []);

  useEffect(() => {
    const pmrem = new THREE.PMREMGenerator(gl);
    const env = pmrem.fromScene(new RoomEnvironment(), 0.03);
    scene.environment = env.texture;
    scene.environmentIntensity = 0.32;
    return () => { env.dispose(); pmrem.dispose(); };
  }, [gl, scene]);

  const assets = useMemo(() => {
    const atlas = new Atlas();
    const sphere = new THREE.SphereGeometry(1, 28, 20);
    const cells = new Float32Array(MAX * 2);
    for (let i = 0; i < MAX; i++) { cells[i * 2] = i % COLS; cells[i * 2 + 1] = ROWS - 1 - Math.floor(i / COLS); }
    sphere.setAttribute("cell", new THREE.InstancedBufferAttribute(cells, 2));
    const curve = new THREE.CatmullRomCurve3([[0, -0.86, 0.15], [0, -1.12, 0.2], [0.12, -1.3, 0.35], [0.42, -1.4, 0.55], [0.74, -1.42, 0.7]].map(([x, y, z]) => new THREE.Vector3(x, y, z)));
    const face = document.createElement("canvas");
    face.width = face.height = 512;
    const faceTexture = new THREE.CanvasTexture(face);
    faceTexture.colorSpace = THREE.SRGBColorSpace;
    return {
      atlas, sphere, curve, face, faceTexture,
      ball: ballMaterial(atlas.texture),
      half: new THREE.SphereGeometry(1, 40, 20, 0, Math.PI * 2, 0, Math.PI / 2),
      tube: new THREE.TubeGeometry(curve, 40, 0.2, 20, false),
      shell: new THREE.MeshPhysicalMaterial({ color: "#ffb726", roughness: 0.22, metalness: 0.25, clearcoat: 1, side: THREE.DoubleSide, transparent: true }),
      gold: new THREE.MeshStandardMaterial({ color: "#ffb726", metalness: 0.95, roughness: 0.22 }),
      pale: new THREE.MeshStandardMaterial({ color: "#ffd98a", metalness: 0.9, roughness: 0.2 }),
      glass: new THREE.ShaderMaterial({
        transparent: true, depthWrite: false,
        uniforms: { a: { value: new THREE.Color("#8fd8ff") }, b: { value: new THREE.Color("#ffffff") } },
        vertexShader: "varying vec3 n; varying vec3 v; void main(){ vec4 p = modelViewMatrix*vec4(position,1.); n = normalize(normalMatrix*normal); v = normalize(-p.xyz); gl_Position = projectionMatrix*p; }",
        fragmentShader: "varying vec3 n; varying vec3 v; uniform vec3 a; uniform vec3 b; void main(){ float f = pow(1.-abs(dot(n,v)), 2.6); float s = smoothstep(.93,.985,dot(n, normalize(vec3(-.45,.62,.64)))); gl_FragColor = vec4(mix(a,b,s), f*.75 + s*.55 + .035); }",
      }),
      light: new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, uniforms: { k: { value: 0 }, t: { value: 0 } },
        vertexShader: "varying vec2 p; void main(){ p = uv*2.-1.; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }",
        fragmentShader: "varying vec2 p; uniform float k; uniform float t; void main(){ float r = length(p); float a = atan(p.y,p.x); float w = .5+.5*sin(a*12.+t*.7); w = mix(w, .5+.5*sin(a*7.-t*.45), .45); float glow = exp(-r*r*5.); float beam = pow(w,2.2)*smoothstep(1.,.25,r); gl_FragColor = vec4(mix(vec3(1.,.62,.08), vec3(1.,.9,.55), glow), clamp((beam*.75+glow*.7)*k,0.,.9)); }",
      }),
    };
  }, []);
  useEffect(() => () => {
    for (const item of Object.values(assets)) if (item instanceof THREE.BufferGeometry || item instanceof THREE.Material || item instanceof THREE.Texture) item.dispose();
    assets.atlas.texture.dispose();
  }, [assets]);

  const balls = useMemo<Ball[]>(() => Array.from({ length: MAX }, () => ({
    p: new THREE.Vector3(rand(-0.5, 0.5), rand(-0.7, 0.5), rand(-0.5, 0.5)), v: new THREE.Vector3(), scale: 0.01, alive: false,
    q: new THREE.Quaternion().setFromEuler(new THREE.Euler(rand(-0.4, 0.4), rand(-0.6, 0.6), rand(-0.4, 0.4))),
  })), []);

  // Yig'ishda har kelgan odam yangi shar bo'lib tepadan tushadi; joy qolmasa eng eskisini almashtiradi
  useEffect(() => onDrop((face) => {
    const i = s.current.next++ % MAX;
    assets.atlas.face(i, face);
    const b = balls[i];
    b.alive = true;
    b.scale = 0.4;
    b.p.set(rand(-0.12, 0.12), 0.66, rand(-0.12, 0.12));
    b.v.set(rand(-0.6, 0.6), -2.2, rand(-0.6, 0.6));
  }), []);

  useFrame((state, rawDelta) => {
    const stage = getStage(), me = s.current, now = performance.now(), time = state.clock.elapsedTime;
    const dt = Math.min(rawDelta, 1 / 30);

    // Sekin qurilmada yengil CSS ko'rinishga o'tamiz
    const p = perf.current;
    if (p.checks < 3 && rawDelta < 0.5) {
      p.frames++; p.time += rawDelta;
      if (p.time > 1.6) {
        if (p.frames / p.time < 22 && p.checks > 0) onSlow();
        p.checks++; p.frames = 0; p.time = 0;
      }
    }

    const key = `${stage.mode}|${stage.count}|${stage.faces.length}|${stage.winner?.username ?? ""}`;
    if (me.key !== key) {
      const was = me.key.split("|")[0];
      me.key = key;
      if (stage.mode === "collect") {
        if (was !== "collect") { balls.forEach((b, i) => { b.alive = i < 5; assets.atlas.plain(i); }); me.next = 0; }
      } else {
        balls.forEach((b, i) => {
          if (i >= stage.count) b.alive = false;
          else if (!b.alive) { b.alive = true; b.scale = 0.01; b.v.set(0, 0, 0); b.p.set(rand(-0.55, 0.55), rand(-0.5, 0.6), rand(-0.55, 0.55)); }
          if (stage.faces[i]) assets.atlas.face(i, stage.faces[i]);
          else if (!stage.faces.length) assets.atlas.plain(i);
        });
        me.exiting = false;
        me.open = stage.mode === "won" && was === "spin" ? me.open : 0;
        if (stage.winner) {
          const { winner } = stage;
          me.winner = winner.username;
          const paint = (image: HTMLImageElement | null) => {
            const g = assets.face.getContext("2d")!;
            g.fillStyle = toneOf(winner.username);
            g.fillRect(0, 0, 512, 512);
            paintFace(g, winner, image, 256, 256, 256);
            assets.faceTexture.needsUpdate = true;
          };
          paint(null);
          void loadFace(winner.avatar).then((image) => image && me.winner === winner.username && paint(image));
        }
      }
    }
    if (assets.atlas.dirty) { assets.atlas.dirty = false; assets.atlas.texture.needsUpdate = true; }

    const spinning = stage.mode === "spin", phase = spinning ? stage.phase : null;
    const since = (now - stage.phaseAt) / 1000;

    // Joylashuv: ekranlar orasida silliq ko'chadi, tanlashda kamera yaqinlashadi
    const ease = 1 - Math.exp(-dt * 6);
    const spot = place(stage, size.width, size.height, insets.top);
    const unit = viewport.getCurrentViewport(camera, [0, 0, 0]).height / size.height;
    const x = (spot.cx - size.width / 2) * unit, y = (size.height / 2 - spot.cy) * unit;
    if (me.ready) { root.current.position.x += (x - root.current.position.x) * ease; root.current.position.y += (y - root.current.position.y) * ease; }
    else root.current.position.set(x, y, 0);
    const zoom = phase === "mix" ? 1.14 : phase === "slow" ? 1.24 : phase === "exit" ? 1.06 : 1;
    me.zoom += (zoom - me.zoom) * (1 - Math.exp(-dt * 1.8));
    const scale = spot.r * unit * me.zoom;
    root.current.scale.setScalar(me.ready ? root.current.scale.x + (scale - root.current.scale.x) * ease : scale);
    me.ready = true;
    root.current.rotation.y = Math.sin(time * 0.3) * 0.25 + state.pointer.x * 0.2 + (phase === "slow" ? Math.sin(since * 1.2) * 0.25 : 0);
    root.current.rotation.x = Math.sin(time * 0.23) * 0.08 - state.pointer.y * 0.1 + (me.zoom - 1) * 0.7;
    front.current.position.copy(root.current.position);
    front.current.scale.copy(root.current.scale);

    const wantedSpin = phase === "mix" ? 30 : phase === "gather" ? 6 : phase === "slow" ? 3 : phase === "exit" ? 1.6 : stage.mode === "collect" ? 4 : 2.2;
    me.spin += (wantedSpin - me.spin) * (1 - Math.exp(-dt * (phase === "slow" ? 3 : 2.6)));
    ring.current.rotation.z += dt * me.spin * 0.3;
    if (spinning) sound.rumble(phase === "exit" || phase === "open" ? 0 : clamp01(me.spin / 30));

    // Sharlar fizikasi
    me.radius += (radiusFor(stage.mode === "collect" ? MAX : stage.count) - me.radius) * ease;
    const BR = me.radius, steps = 2, h = dt / steps;
    let hit = 0;
    for (let n = 0; n < steps; n++) {
      for (const b of balls) {
        if (!b.alive) continue;
        b.v.y -= 3.2 * h;
        // Aylanayotgan baraban devori sharlarni yuqoriga olib chiqadi
        const wall = Math.max(0, b.p.length() - 0.45);
        b.v.x += -b.p.y * me.spin * wall * h * 2;
        b.v.y += b.p.x * me.spin * wall * h * 2;
        if (me.spin > 8) {
          b.v.z += Math.sin(time * 9 + b.p.x * 8) * me.spin * 0.3 * h;
          b.v.y += Math.max(0, -b.p.y - 0.3) * me.spin * 0.55 * h; // pastdan puflangan havo
        }
        b.v.multiplyScalar(1 - (phase === "slow" || phase === "exit" ? 1.7 : 0.5) * h);
        b.p.addScaledVector(b.v, h);
        const dist = b.p.length(), limit = 0.97 - BR;
        if (dist > limit) {
          tmp.d.copy(b.p).divideScalar(dist);
          b.p.copy(tmp.d).multiplyScalar(limit);
          const vn = b.v.dot(tmp.d);
          if (vn > 0) b.v.addScaledVector(tmp.d, -1.5 * vn);
        }
      }
      for (let i = 0; i < MAX; i++) {
        const a = balls[i];
        if (!a.alive) continue;
        for (let j = i + 1; j < MAX; j++) {
          const b = balls[j];
          if (!b.alive) continue;
          tmp.d.subVectors(b.p, a.p);
          const dist = tmp.d.length();
          if (dist > 2 * BR || dist < 1e-5) continue;
          tmp.d.divideScalar(dist);
          const push = (2 * BR - dist) / 2;
          a.p.addScaledVector(tmp.d, -push);
          b.p.addScaledVector(tmp.d, push);
          const rel = (b.v.x - a.v.x) * tmp.d.x + (b.v.y - a.v.y) * tmp.d.y + (b.v.z - a.v.z) * tmp.d.z;
          if (rel < 0) { a.v.addScaledVector(tmp.d, rel * 0.85); b.v.addScaledVector(tmp.d, -rel * 0.85); hit = Math.max(hit, -rel); }
        }
      }
    }
    if (spinning && hit > 1.4) sound.pop(Math.min(1, hit / 5));
    balls.forEach((b, i) => {
      b.scale = b.alive ? Math.min(1, b.scale + dt * 4) : 0;
      const speed = b.v.length();
      if (speed > 0.02) {
        tmp.a.set(b.v.z, 0.3 * b.v.x, -b.v.x).normalize();
        b.q.premultiply(tmp.q.setFromAxisAngle(tmp.a, (speed / BR) * dt * 0.35));
      }
      mesh.current.setMatrixAt(i, tmp.m.compose(b.p, b.q, tmp.s.setScalar(b.scale * BR)));
    });
    mesh.current.instanceMatrix.needsUpdate = true;

    // Truba faqat tanlashda ko'rinadi (telefonda pastida yozuv bor)
    const grow = tube.current.scale.x + ((spinning && phase !== "open" ? 1 : 0) - tube.current.scale.x) * ease;
    tube.current.scale.setScalar(Math.max(0.001, grow));
    tube.current.visible = grow > 0.02;

    // G'olib shari: teshikka tushadi, trubadan o'tadi, oldinga chiqib ochiladi
    const out = phase === "exit" || phase === "open" || (stage.mode === "won" && stage.winner !== null);
    hero.current.visible = out;
    rays.current.visible = out && me.open > 0;
    if (phase === "exit" && !me.exiting) {
      me.exiting = true;
      me.open = 0;
      let low = 0;
      balls.forEach((b, i) => { if (b.alive && b.p.y < balls[low].p.y) low = i; });
      me.exitFrom.copy(balls[low].p);
      balls[low].alive = false;
    }
    if (out) {
      const length = (SHOW.open - SHOW.exit) / 1000, group = front.current;
      // Oldinga chiqqan shar perspektivada chetga siljimasin: kamera va baraban markazi chizig'ida turadi
      const near = 1 - (1.5 * group.scale.x) / 10;
      const centre = tmp.d.set(((near - 1) * group.position.x) / group.scale.x, ((near - 1) * group.position.y) / group.scale.x, 1.5);
      const k = phase === "exit" ? clamp01(since / length) : 1;
      const at = hero.current.position;
      if (k < 0.2) at.lerpVectors(me.exitFrom, tmp.a.copy(assets.curve.getPoint(0)), smooth(k / 0.2));
      else if (k < 0.62) at.copy(assets.curve.getPoint(smooth((k - 0.2) / 0.42)));
      else { at.lerpVectors(tmp.a.copy(assets.curve.getPoint(1)), centre, smooth((k - 0.62) / 0.38)); at.y += Math.sin(clamp01((k - 0.62) / 0.38) * Math.PI) * 0.3; }
      hero.current.scale.setScalar(THREE.MathUtils.lerp(BR, HERO * near, smooth((k - 0.62) / 0.38)));
      hero.current.rotation.z = (1 - k) * -9;
      if (phase !== "exit") me.open = Math.min(1, me.open + dt / 0.9);
      const open = me.open, apart = smooth(open * 1.3);
      halves.current.forEach((half, i) => {
        const side = i === 0 ? 1 : -1;
        half!.position.set(0, side * apart * 1.15, -apart * 0.4);
        half!.rotation.set((i === 0 ? 0 : Math.PI) - side * apart * 1.1, 0, 0);
      });
      assets.shell.opacity = 1 - smooth((open - 0.55) / 0.45);
      const back = open < 0.15 ? 0 : 1 + 2.2 * Math.pow((open - 0.15) / 0.85 - 1, 3) + 1.2 * Math.pow((open - 0.15) / 0.85 - 1, 2);
      disc.current.scale.setScalar(Math.max(0.001, back));
      disc.current.visible = open > 0.15;
      rays.current.scale.setScalar(1 + 1.7 * smooth(open));
      rays.current.position.set(at.x, at.y, at.z - 0.5);
      assets.light.uniforms.k.value = smooth(open * 1.6);
      assets.light.uniforms.t.value = time;
      flash.current.intensity = 40 * Math.sin(Math.min(1, open) * Math.PI);
    } else flash.current.intensity = 0;
  });

  return (
    <>
      <ambientLight intensity={0.55} />
      <directionalLight position={[-4, 6, 5]} intensity={2.1} />
      <pointLight position={[3, -2, 3]} intensity={9} color="#26d0ce" />
      <pointLight position={[-3, -3, 1]} intensity={7} color="#ffb726" />
      <group ref={root}>
        <instancedMesh ref={mesh} args={[assets.sphere, assets.ball, MAX]} frustumCulled={false} />
        <mesh material={assets.glass} renderOrder={5}><sphereGeometry args={[1, 64, 48]} /></mesh>
        <group rotation={[1.25, 0.3, 0]}>
          <group ref={ring}>
            <mesh material={assets.gold}><torusGeometry args={[1.12, 0.035, 16, 96]} /></mesh>
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <mesh key={i} material={assets.pale} position={[Math.cos((i * Math.PI) / 3) * 1.12, Math.sin((i * Math.PI) / 3) * 1.12, 0]}><sphereGeometry args={[0.065, 20, 16]} /></mesh>
            ))}
          </group>
        </group>
      </group>
      <group ref={front}>
        <group ref={tube} scale={0.001}>
          <mesh geometry={assets.tube} material={assets.glass} renderOrder={6} />
          {[0.08, 1].map((k) => {
            const at = assets.curve.getPoint(k), to = at.clone().add(assets.curve.getTangent(k));
            return <mesh key={k} position={at} material={assets.gold} onUpdate={(m) => m.parent && m.lookAt(m.parent.localToWorld(to.clone()))}><torusGeometry args={[0.21, 0.03, 12, 40]} /></mesh>;
          })}
        </group>
        <mesh ref={rays} material={assets.light} renderOrder={7} visible={false}><planeGeometry args={[2.4, 2.4]} /></mesh>
        <group ref={hero} visible={false}>
          {[0, 1].map((i) => <mesh key={i} ref={(m) => { halves.current[i] = m; }} geometry={assets.half} material={assets.shell} rotation={[i * Math.PI, 0, 0]} renderOrder={9} />)}
          <group ref={disc}>
            <mesh renderOrder={8}><circleGeometry args={[0.93, 64]} /><meshBasicMaterial map={assets.faceTexture} toneMapped={false} /></mesh>
            <mesh material={assets.gold} renderOrder={8}><torusGeometry args={[0.97, 0.06, 16, 96]} /></mesh>
          </group>
          <pointLight ref={flash} color="#ffc95c" position={[0, 0, 1]} intensity={0} />
        </group>
      </group>
    </>
  );
}

export default function DrumScene({ onSlow }: { onSlow: () => void }) {
  const { visible } = useStage();
  return (
    <Canvas
      dpr={[1, 1.75]} camera={{ position: [0, 0, 10], fov: 35 }} frameloop={visible ? "always" : "never"}
      flat gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }} style={{ pointerEvents: "none" }}
      eventSource={document.body} eventPrefix="client"
    >
      <Machine onSlow={onSlow} />
    </Canvas>
  );
}
