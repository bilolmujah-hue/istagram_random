import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { getStage, MAX_BALLS, place, useStage } from "../lib/stage";
import { insets } from "../lib/tg";

const COLORS = ["#ffb726", "#26d0ce", "#f2f5ff", "#3d63f0"];
const MAX = MAX_BALLS;
/** Shar radiusi (baraban radiusi 1): ko'p bo'lsa kichrayadi, umumiy hajm bir xil qoladi. */
const radiusFor = (count: number) => 0.17 * Math.min(1, Math.cbrt(32 / count));
const BUBBLES = 12;

/** Lotereya shari: rangli sirt, oq doira ichida komment belgisi. */
function ballTexture(color: string, glyph: number) {
  const c = document.createElement("canvas");
  c.width = 512; c.height = 256;
  const g = c.getContext("2d")!;
  g.fillStyle = color;
  g.fillRect(0, 0, 512, 256);
  for (const x of [128, 384]) {
    g.fillStyle = color === "#f2f5ff" ? "#0a1240" : "#f7f9ff";
    g.beginPath(); g.arc(x, 128, 52, 0, 7); g.fill();
    g.fillStyle = color === "#f2f5ff" ? "#f7f9ff" : "#0a1240";
    if (glyph === 0) {
      g.font = "700 74px Onest Variable, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("@", x, 126);
    } else if (glyph === 1) {
      g.beginPath(); g.moveTo(x, 160); g.bezierCurveTo(x - 58, 122, x - 30, 84, x, 112); g.bezierCurveTo(x + 30, 84, x + 58, 122, x, 160); g.fill();
    } else {
      for (const d of [-22, 0, 22]) { g.beginPath(); g.arc(x + d, 128, 8, 0, 7); g.fill(); }
    }
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

function bubbleGeometry() {
  const s = new THREE.Shape();
  const w = 0.3, h = 0.2, r = 0.12;
  s.moveTo(-w + r, -h); s.lineTo(-0.16, -h); s.lineTo(-0.24, -h - 0.13); s.lineTo(-0.02, -h); s.lineTo(w - r, -h);
  s.quadraticCurveTo(w, -h, w, -h + r); s.lineTo(w, h - r); s.quadraticCurveTo(w, h, w - r, h);
  s.lineTo(-w + r, h); s.quadraticCurveTo(-w, h, -w, h - r); s.lineTo(-w, -h + r); s.quadraticCurveTo(-w, -h, -w + r, -h);
  const g = new THREE.ExtrudeGeometry(s, { depth: 0.06, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.03, bevelSegments: 3, curveSegments: 6 });
  g.center();
  return g;
}

type Ball = { p: THREE.Vector3; v: THREE.Vector3; q: THREE.Quaternion; scale: number; alive: boolean };
type Bubble = { from: THREE.Vector3; bend: THREE.Vector3; t: number; speed: number };
const rand = (a: number, b: number) => a + Math.random() * (b - a);

function Machine({ onSlow }: { onSlow: () => void }) {
  const { gl, scene, viewport, size } = useThree();
  const root = useRef<THREE.Group>(null!);
  const ring = useRef<THREE.Group>(null!);
  const ballRefs = useRef<(THREE.InstancedMesh | null)[]>([]);
  const radius = useRef(0.17);
  const lastCount = useRef(0);
  const bubbleRefs = useRef<(THREE.Mesh | null)[]>([]);
  const lastMode = useRef("");
  const next = useRef(0);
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
    const materials = COLORS.flatMap((c) => [0, 1, 2].map((g) => new THREE.MeshPhysicalMaterial({
      map: ballTexture(c, g), roughness: 0.28, clearcoat: 1, clearcoatRoughness: 0.08,
    })));
    return {
      materials,
      sphere: new THREE.SphereGeometry(1, 28, 20),
      bubble: bubbleGeometry(),
      bubbleMaterials: COLORS.map((c) => new THREE.MeshPhysicalMaterial({ color: c, roughness: 0.3, clearcoat: 1 })),
      rim: new THREE.ShaderMaterial({
        transparent: true, depthWrite: false,
        uniforms: { a: { value: new THREE.Color("#8fd8ff") }, b: { value: new THREE.Color("#ffffff") } },
        vertexShader: "varying vec3 n; varying vec3 v; void main(){ vec4 p = modelViewMatrix*vec4(position,1.); n = normalize(normalMatrix*normal); v = normalize(-p.xyz); gl_Position = projectionMatrix*p; }",
        fragmentShader: "varying vec3 n; varying vec3 v; uniform vec3 a; uniform vec3 b; void main(){ float f = pow(1.-abs(dot(n,v)), 2.6); float s = smoothstep(.93,.985,dot(n, normalize(vec3(-.45,.62,.64)))); gl_FragColor = vec4(mix(a,b,s), f*.75 + s*.55 + .035); }",
      }),
    };
  }, []);
  useEffect(() => () => {
    assets.materials.forEach((m) => { m.map?.dispose(); m.dispose(); });
    assets.sphere.dispose(); assets.bubble.dispose(); assets.rim.dispose();
    assets.bubbleMaterials.forEach((m) => m.dispose());
  }, [assets]);

  const balls = useMemo<Ball[]>(() => Array.from({ length: MAX }, () => ({
    p: new THREE.Vector3(rand(-0.5, 0.5), rand(-0.7, 0.5), rand(-0.5, 0.5)), v: new THREE.Vector3(), scale: 1, alive: false,
    q: new THREE.Quaternion().setFromEuler(new THREE.Euler(rand(0, 6), rand(0, 6), rand(0, 6))),
  })), []);
  const launch = (b: Bubble, first = false) => {
    const angle = rand(-0.12, 1.12) * Math.PI; // yon va tepadan: pastdagi matnni yopmaydi
    b.from.set(Math.cos(angle) * rand(2.6, 3.4), Math.sin(angle) * rand(2.4, 3.6), rand(-1.5, 1.5));
    b.bend.set(-Math.sin(angle) * Math.sign(Math.cos(angle)), Math.abs(Math.cos(angle)), rand(-0.6, 0.9)).multiplyScalar(rand(0.5, 1.2));
    b.t = first ? rand(-1.6, 0) : rand(-0.5, 0);
    b.speed = rand(0.5, 0.8);
  };
  const bubbles = useMemo<Bubble[]>(() => Array.from({ length: BUBBLES }, () => {
    const b = { from: new THREE.Vector3(), bend: new THREE.Vector3(), t: 0, speed: 1 };
    launch(b, true);
    return b;
  }), []);

  useFrame((state, rawDelta) => {
    const stage = getStage();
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

    if (lastMode.current !== stage.mode || lastCount.current !== stage.count) {
      if (stage.mode === "collect") {
        balls.forEach((b, i) => { b.alive = i < 3; });
        next.current = 3;
        bubbles.forEach((b) => launch(b, true));
      } else balls.forEach((b, i) => {
        if (i >= stage.count) b.alive = false;
        else if (!b.alive) { b.alive = true; b.scale = 0.01; b.v.set(0, 0, 0); b.p.set(rand(-0.55, 0.55), rand(-0.5, 0.6), rand(-0.55, 0.55)); }
      });
      lastCount.current = stage.count;
      lastMode.current = stage.mode;
    }

    // Joylashuv: ekranlar orasida silliq ko'chadi
    const ease = 1 - Math.exp(-dt * 6);
    const spot = place(stage, size.width, size.height, insets.top);
    const unit = viewport.height / size.height;
    root.current.scale.setScalar(THREE.MathUtils.lerp(root.current.scale.x, spot.r * unit, root.current.scale.x < 0.02 ? 1 : ease));
    root.current.position.y = THREE.MathUtils.lerp(root.current.position.y, (size.height / 2 - spot.cy) * unit, state.clock.elapsedTime < 0.1 ? 1 : ease);
    root.current.rotation.y = Math.sin(state.clock.elapsedTime * 0.3) * 0.25 + state.pointer.x * 0.2;
    root.current.rotation.x = Math.sin(state.clock.elapsedTime * 0.23) * 0.08 - state.pointer.y * 0.1;
    ring.current.rotation.z += dt * (stage.mode === "spin" ? 5 : stage.mode === "collect" ? 0.9 : 0.25);

    // Sharlar fizikasi
    radius.current += (radiusFor(stage.count) - radius.current) * ease;
    const BR = radius.current;
    const spin = stage.mode === "spin" ? 17 : stage.mode === "collect" ? 3.4 : 2.2;
    const steps = 2, h = dt / steps;
    for (let s = 0; s < steps; s++) {
      for (const b of balls) {
        if (!b.alive) continue;
        b.v.y -= 3.2 * h;
        // Aylanayotgan baraban devori sharlarni yuqoriga olib chiqadi
        const wall = Math.max(0, b.p.length() - 0.45);
        b.v.x += -b.p.y * spin * wall * h * 2;
        b.v.y += b.p.x * spin * wall * h * 2;
        if (stage.mode === "spin") b.v.z += Math.sin(state.clock.elapsedTime * 9 + b.p.x * 8) * 5 * h;
        b.v.multiplyScalar(1 - 0.5 * h);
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
          if (rel < 0) { a.v.addScaledVector(tmp.d, rel * 0.8); b.v.addScaledVector(tmp.d, -rel * 0.8); }
        }
      }
    }
    balls.forEach((b, i) => {
      const mesh = ballRefs.current[i % 12];
      if (!mesh) return;
      b.scale = b.alive ? Math.min(1, b.scale + dt * 4) : 0;
      const speed = b.v.length();
      if (speed > 0.02) {
        tmp.a.set(b.v.z, 0.3 * b.v.x, -b.v.x).normalize();
        b.q.premultiply(tmp.q.setFromAxisAngle(tmp.a, (speed / BR) * dt * 0.35));
      }
      mesh.setMatrixAt(Math.floor(i / 12), tmp.m.compose(b.p, b.q, tmp.s.setScalar(b.scale * BR)));
      mesh.instanceMatrix.needsUpdate = true;
    });

    // Komment pufakchalari uchib kelib sharga aylanadi
    bubbles.forEach((b, i) => {
      const mesh = bubbleRefs.current[i];
      if (!mesh) return;
      if (stage.mode !== "collect") { mesh.visible = false; return; }
      b.t += dt * b.speed;
      mesh.visible = b.t > 0;
      if (b.t <= 0) return;
      const k = Math.min(1, b.t), pull = k * k * (3 - 2 * k);
      mesh.position.copy(b.from).multiplyScalar(1 - pull).addScaledVector(b.bend, Math.sin(k * Math.PI) * 0.9);
      mesh.scale.setScalar(Math.min(1, k * 6) * (1 - 0.6 * pull));
      mesh.rotation.set(Math.sin(k * 5 + i) * 0.35, Math.sin(k * 4 + i * 2) * 0.6, Math.sin(k * 6 + i) * 0.25);
      if (k >= 1 || (k > 0.6 && mesh.position.length() < 0.75)) {
        const ball = balls[next.current++ % stage.count];
        ball.alive = true;
        ball.scale = 0.3;
        ball.p.copy(mesh.position).clampLength(0, 0.75);
        ball.v.copy(b.from).multiplyScalar(-0.5);
        launch(b);
      }
    });
  });

  const lights = size.width > 0;
  return (
    <>
      <ambientLight intensity={0.55} />
      {lights && <directionalLight position={[-4, 6, 5]} intensity={2.1} />}
      <pointLight position={[3, -2, 3]} intensity={9} color="#26d0ce" />
      <pointLight position={[-3, -3, 1]} intensity={7} color="#ffb726" />
      <group ref={root} scale={0.001}>
        {assets.materials.map((_, i) => (
          <instancedMesh key={i} ref={(m) => { ballRefs.current[i] = m; }} args={[assets.sphere, assets.materials[(i * 5) % 12], Math.ceil((MAX - i) / 12)]} frustumCulled={false} />
        ))}
        {bubbles.map((_, i) => (
          <mesh key={i} ref={(m) => { bubbleRefs.current[i] = m; }} geometry={assets.bubble} material={assets.bubbleMaterials[i % 4]} visible={false} />
        ))}
        <mesh material={assets.rim} renderOrder={5}><sphereGeometry args={[1, 64, 48]} /></mesh>
        <group rotation={[1.25, 0.3, 0]}>
          <group ref={ring}>
            <mesh><torusGeometry args={[1.12, 0.035, 16, 96]} /><meshStandardMaterial color="#ffb726" metalness={0.95} roughness={0.22} /></mesh>
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <mesh key={i} position={[Math.cos((i * Math.PI) / 3) * 1.12, Math.sin((i * Math.PI) / 3) * 1.12, 0]}>
                <sphereGeometry args={[0.065, 20, 16]} /><meshStandardMaterial color="#ffd98a" metalness={0.9} roughness={0.2} />
              </mesh>
            ))}
          </group>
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
