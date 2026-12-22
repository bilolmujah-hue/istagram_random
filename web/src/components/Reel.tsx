import confetti from "canvas-confetti";
import { motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { num } from "../lib/format";
import { sound, stopRumble } from "../lib/sound";
import { getStage, place, reducedMotion, setPhase, SHOW, SHOW_END, useDrum, type Face, type Phase } from "../lib/stage";
import { haptic, insets } from "../lib/tg";

/** Konfetti g'olib shari ochilgan joydan otiladi. */
export function party() {
  haptic.success();
  if (reducedMotion()) return undefined;
  const base = { colors: ["#ffb726", "#26d0ce", "#f2f5ff", "#3d63f0"], disableForReducedMotion: true, zIndex: 30, ticks: 220 };
  const spot = place(getStage(), innerWidth, innerHeight, insets.top);
  const x = spot.cx / innerWidth, y = spot.cy / innerHeight;
  void confetti({ ...base, particleCount: 110, spread: 95, startVelocity: 44, origin: { x, y } });
  return window.setTimeout(() => {
    void confetti({ ...base, particleCount: 45, angle: 60, spread: 60, origin: { x: 0, y: 0.6 } });
    void confetti({ ...base, particleCount: 45, angle: 120, spread: 60, origin: { x: Math.min(1, x * 2), y: 0.6 } });
  }, 260);
}

const TITLE: Record<Phase, string> = {
  gather: "Odamlar barabanda", mix: "Aralashtirilmoqda", slow: "G‘olib tanlanmoqda", exit: "Shar chiqyapti", open: "G‘olib",
};

/** Natija serverda allaqachon tanlangan; bu yerda faqat ko'rsatiladi. */
export function Reel({ count, faces, winners, onDone }: { count: number; faces: Face[]; winners: Face[]; onDone: (shown: boolean) => void }) {
  const winner = winners[0];
  useDrum("spin", 0.29, 0.34, { count, faces, winner });
  const [phase, show] = useState<Phase>("gather");
  const name = useRef<HTMLSpanElement>(null);
  const done = useRef(onDone);
  done.current = onDone;
  useEffect(() => {
    if (reducedMotion()) { done.current(false); return; }
    let confettiTimer: number | undefined;
    const enter = (p: Phase) => {
      setPhase(p);
      show(p);
      if (p === "exit") { haptic.heavy(); sound.slide(); }
      if (p === "open") { confettiTimer = party(); sound.win(); }
    };
    const timers = (Object.keys(SHOW) as Phase[]).map((p) => window.setTimeout(() => enter(p), SHOW[p]));
    timers.push(window.setTimeout(() => done.current(true), SHOW_END));
    // Ismlar baraban tezligida almashadi va u bilan birga sekinlashadi
    const started = performance.now();
    let frame = 0, next = 0, i = 0;
    const names = faces.length ? faces : winners;
    const tick = (now: number) => {
      const t = now - started;
      if (t >= SHOW.exit) return;
      if (t >= next && name.current) {
        name.current.textContent = `@${names[i++ % names.length].username}`;
        haptic.tick();
        next = t + (t < SHOW.mix ? 220 : t < SHOW.slow ? 75 : 75 + ((t - SHOW.slow) / (SHOW.exit - SHOW.slow)) ** 2 * 420);
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => { timers.forEach(clearTimeout); clearTimeout(confettiTimer); cancelAnimationFrame(frame); stopRumble(); };
  }, []);
  const open = phase === "open";
  return (
    <main className="page justify-end text-center" aria-label="G‘olib tanlanmoqda">
      <h1 aria-live="polite" className="pr-0! text-[clamp(18px,5.2vw,26px)]">{open && winners.length > 1 ? `${winners.length} ta g‘olib` : TITLE[phase]}</h1>
      <p className="mt-1.5 font-semibold text-turquoise-ink">{num(count)} kishi, har biriga bitta imkoniyat</p>
      <div className={`mt-5 grid h-[76px] place-items-center overflow-hidden rounded-[22px] border-[3px] bg-surface px-4 transition-[border-color,box-shadow] duration-300 ${open ? "border-saffron shadow-[0_0_60px_rgb(255_183_38/.45)]" : "border-line"}`}>
        {open ? (
          <motion.span initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", damping: 12, stiffness: 220 }}
            className="font-display w-full truncate text-[clamp(18px,5.8vw,26px)] font-bold text-saffron-ink">@{winner.username}</motion.span>
        ) : phase === "exit" ? <span aria-hidden className="font-display text-3xl font-bold text-saffron-ink">?</span>
          : <span ref={name} aria-hidden className="font-display w-full truncate text-[clamp(16px,5vw,22px)] font-bold" />}
      </div>
      <button className="link mt-5 self-center px-6" onClick={() => done.current(open)}>O‘tkazib yuborish</button>
    </main>
  );
}
