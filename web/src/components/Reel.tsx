import { animate } from "framer-motion";
import { useEffect, useMemo, useRef, useState } from "react";
import { num } from "../lib/format";
import { reducedMotion, useDrum } from "../lib/stage";
import { haptic } from "../lib/tg";

const ROW = 64;
const VISIBLE = 3;
const INTRO = 1.3;
const SECONDS = 4.6;

/** Natija serverda allaqachon tanlangan; bu yerda faqat ko'rsatiladi. */
export function Reel({ count, names, winner, onDone }: { count: number; names: string[]; winner: string; onDone: () => void }) {
  useDrum("spin", 0.3, 0.34, true, count);
  const [picking, setPicking] = useState(false);
  const track = useRef<HTMLDivElement>(null);
  const done = useRef(onDone);
  done.current = onDone;
  const rows = useMemo(() => {
    const others = names.filter((n) => n !== winner);
    const pool = others.length ? others : [winner];
    return [...Array.from({ length: 46 }, (_, i) => pool[i % pool.length]), winner, pool[3 % pool.length], pool[7 % pool.length]];
  }, []);
  useEffect(() => {
    if (reducedMotion()) { done.current(); return; }
    let last = -1, lastTick = 0;
    let hold = 0;
    const end = (rows.length - 3) * ROW;
    const run = animate(0, end, {
      duration: SECONDS, delay: INTRO, ease: [0.12, 0.62, 0.1, 1],
      onUpdate: (y) => {
        if (!track.current) return;
        track.current.style.transform = `translateY(${-y}px)`;
        const row = Math.round(y / ROW);
        if (row !== last && performance.now() - lastTick > 45) { haptic.tick(); lastTick = performance.now(); }
        last = row;
      },
      onComplete: () => { haptic.heavy(); hold = window.setTimeout(() => done.current(), 550); },
    });
    const phase = setTimeout(() => setPicking(true), INTRO * 1000);
    return () => { run.stop(); clearTimeout(hold); clearTimeout(phase); };
  }, []);
  return (
    <main className="page justify-end" aria-label="G‘olib tanlanmoqda">
      <h1 aria-live="polite" className="mb-3 pr-0! text-center text-[clamp(17px,5vw,24px)]">{picking ? "G‘olib tanlanmoqda" : `${num(count)} ta komment ajratildi`}</h1>
      <div className={`relative transition-opacity duration-300 ${picking ? "" : "opacity-0"} -mx-5 overflow-hidden wide:-mx-8`} style={{ height: ROW * VISIBLE, maskImage: "linear-gradient(transparent, #000 34%, #000 66%, transparent)" }}>
        <div ref={track} style={{ paddingTop: ROW, willChange: "transform" }}>
          {rows.map((n, i) => (
            <p key={i} className="font-display truncate px-8 text-center text-[clamp(17px,5.400vw,24px)] font-bold" style={{ height: ROW, lineHeight: `${ROW}px` }}>@{n}</p>
          ))}
        </div>
        <div aria-hidden className="absolute inset-x-4 rounded-[20px] border-[3px] border-saffron shadow-[0_0_40px_rgb(255_183_38/.35)]" style={{ top: ROW, height: ROW }} />
      </div>
      <button className="link mt-6 self-center px-6" onClick={() => done.current()}>O‘tkazib yuborish</button>
    </main>
  );
}
