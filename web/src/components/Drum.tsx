import { Component, lazy, Suspense, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { isWide, place, reducedMotion, useStage } from "../lib/stage";
import { insets } from "../lib/tg";

const DrumScene = lazy(() => import("./DrumScene"));

function canRun3D() {
  const forced = localStorage.getItem("ir:drum");
  if (forced) return forced === "3d";
  if (reducedMotion() || /Telegram-Android.*; LOW\)/.test(navigator.userAgent)) return false;
  const memory = (navigator as { deviceMemory?: number }).deviceMemory;
  if ((memory && memory <= 2) || navigator.hardwareConcurrency <= 2) return false;
  try {
    const gl = document.createElement("canvas").getContext("webgl2", { failIfMajorPerformanceCaveat: true });
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
    return Boolean(gl);
  } catch {
    return false;
  }
}

class Guard extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}

const PAINT = ["#ffb726", "#26d0ce", "#eef2ff", "#3d63f0"];
const SPOTS = [[24, 62], [40, 74], [57, 76], [72, 64], [33, 50], [50, 58], [66, 48], [46, 38], [60, 30], [30, 34], [18, 46], [76, 40]];

/** WebGL'siz yengil ko'rinish: bir xil g'oya, faqat CSS. */
function CssDrum() {
  const stage = useStage();
  const { mode } = stage;
  const [, redraw] = useState(0);
  useEffect(() => {
    const update = () => redraw((n) => n + 1);
    addEventListener("resize", update);
    return () => removeEventListener("resize", update);
  }, []);
  const { cy, r } = place(stage, innerWidth, innerHeight, insets.top);
  const pace = mode === "spin" ? 0.7 : mode === "collect" ? 2.6 : 5;
  const ball = (color: string): CSSProperties => ({
    background: `radial-gradient(circle at 34% 26%, #fff 0 5%, ${color} 34%, color-mix(in srgb, ${color} 45%, #060b2c) 100%)`,
  });
  return (
    <div className="absolute left-1/2 transition-[top,width] duration-500" style={{ top: cy, width: r * 2, aspectRatio: 1, transform: "translate(-50%,-50%)" }}>
      <div className="absolute -inset-[7%] rounded-full border-[5px] border-saffron" style={{ transform: "rotateX(72deg) rotateY(-14deg)" }} />
      <div className="absolute inset-0 overflow-hidden rounded-full">
        {SPOTS.map(([x, y], i) => (
          <span key={i} className="absolute aspect-square w-[19%] rounded-full" style={{
            left: `${x - 9}%`, top: `${y - 9}%`, ...ball(PAINT[i % 4]), animation: `tumble ${pace + (i % 5) * pace * 0.13}s ${-i * 0.4}s ease-in-out infinite`,
            "--dx": `${((i * 37) % 90) - 45}%`, "--dy": `${-20 - ((i * 53) % 90)}%`,
          } as CSSProperties} />
        ))}
      </div>
      <div className="absolute inset-0 rounded-full" style={{
        background: "radial-gradient(circle at 30% 22%, rgb(255 255 255 / .5) 0 5%, transparent 17%), radial-gradient(circle, transparent 60%, rgb(143 216 255 / .5) 100%)",
        boxShadow: "inset 0 0 0 1.5px rgb(190 225 255 / .45)",
      }} />
      {mode === "collect" && Array.from({ length: 9 }, (_, i) => (
        <span key={i} className="absolute top-1/2 left-1/2 h-6 w-9 motion-reduce:hidden rounded-xl rounded-bl-sm" style={{
          background: PAINT[i % 4], animation: `arrive 2.4s ${i * 0.27}s ease-in infinite backwards`,
          "--fx": `${Math.cos(i * 0.7) * 190}px`, "--fy": `${-Math.abs(Math.sin(i * 0.7)) * 210}px`,
        } as CSSProperties} />
      ))}
    </div>
  );
}

export function Drum() {
  const [webgl, setWebgl] = useState(canRun3D);
  const { visible } = useStage();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Yengil parallax: aylantirilganda baraban orqada qolib, so'nadi
    const onScroll = () => {
      if (!box.current) return;
      const y = isWide(innerWidth, innerHeight) ? 0 : scrollY; // keng ekranda sahna joyida turadi
      box.current.style.transform = `translate3d(0,${-y * 0.55}px,0)`;
      box.current.style.opacity = String(Math.max(0, 1 - y / 380));
    };
    onScroll();
    addEventListener("scroll", onScroll, { passive: true });
    addEventListener("resize", onScroll);
    return () => { removeEventListener("scroll", onScroll); removeEventListener("resize", onScroll); };
  }, []);
  const css = <CssDrum />;
  return (
    <div aria-hidden className={`pointer-events-none fixed inset-0 -z-1 transition-opacity duration-200 ${visible ? "" : "opacity-0"}`}>
      <div ref={box} className="absolute inset-0">
        {webgl ? (
          <Guard fallback={css}><Suspense fallback={null}><DrumScene onSlow={() => localStorage.getItem("ir:drum") || setWebgl(false)} /></Suspense></Guard>
        ) : css}
      </div>
    </div>
  );
}
