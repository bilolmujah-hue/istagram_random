import { useEffect, useRef, useState } from "react";
import { arriving, drop, getStage, isWide, place, useStage, type Face } from "../lib/stage";
import { sound } from "../lib/sound";
import { insets } from "../lib/tg";
import { Avatar } from "./ui";

const EVERY = 190;
const AT_ONCE = 9;

function Chip({ face, onEnd }: { face: Face; onEnd: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const spot = place(getStage(), innerWidth, innerHeight, insets.top);
    const angle = (-0.08 + Math.random() * 1.16) * Math.PI; // yon va tepadan: pastdagi yozuvni yopmaydi
    const far = spot.r * (1.7 + Math.random() * 0.5);
    const edge = isWide(innerWidth, innerHeight) ? spot.cx * 2 : innerWidth; // keng ekranda karta ustiga chiqmaydi
    const x = Math.min(edge - 80, Math.max(70, spot.cx + Math.cos(angle) * far));
    const y = Math.max(insets.top + 26, spot.cy - Math.sin(angle) * far);
    const at = (px: number, py: number, scale: number) => `translate(${px}px,${py}px) translate(-50%,-50%) scale(${scale})`;
    const mouth = spot.cy - spot.r * 0.72;
    const fly = box.current!.animate([
      { transform: at(x, y, 0.3), opacity: 0 },
      { transform: at(x, y, 1), opacity: 1, offset: 0.2, easing: "ease-in-out" },
      { transform: at((x + spot.cx) / 2, Math.min(y, mouth) - spot.r * 0.22, 0.95), opacity: 1, offset: 0.62, easing: "ease-in" },
      { transform: at(spot.cx, mouth, 0.5), opacity: 1 },
    ], { duration: 1250, fill: "both" });
    // Ism yig'ilib, chip dumaloq sharga aylanadi
    label.current!.animate([{ maxWidth: "150px", opacity: 1, offset: 0.5 }, { maxWidth: "0px", opacity: 0, marginInline: "0px" }], { duration: 1000, fill: "both" });
    fly.onfinish = () => { drop(face); sound.pop(); onEnd(); };
    return () => { fly.onfinish = null; fly.cancel(); };
  }, []);
  return (
    <div ref={box} className="absolute top-0 left-0 flex items-center rounded-full bg-surface p-1 opacity-0 shadow-[0_10px_30px_-8px_rgb(3_8_40/.7)] ring-2 ring-saffron/70">
      <Avatar src={face.avatar} name={face.username} size={34} />
      <span ref={label} className="mr-3 ml-2 block max-w-[150px] truncate text-sm font-bold">@{face.username}</span>
    </div>
  );
}

/** Kelgan odamlar birma-bir uchib keladi. Juda ko'p bo'lsa, ortiqchasi to'g'ridan-to'g'ri barabanga tushadi. */
export function Arrivals() {
  const { mode } = useStage();
  const [chips, setChips] = useState<{ id: number; face: Face }[]>([]);
  const flying = useRef(0);
  useEffect(() => {
    if (mode !== "collect") { arriving.length = 0; setChips([]); flying.current = 0; return; }
    let id = 0;
    const timer = setInterval(() => {
      if (document.hidden) return;
      while (arriving.length > 24) drop(arriving.shift()!);
      const face = flying.current < AT_ONCE ? arriving.shift() : undefined;
      if (!face) return;
      flying.current++;
      setChips((c) => [...c, { id: id++, face }]);
    }, EVERY);
    return () => clearInterval(timer);
  }, [mode]);
  return <>{chips.map((c) => <Chip key={c.id} face={c.face} onEnd={() => { flying.current--; setChips((all) => all.filter((x) => x.id !== c.id)); }} />)}</>;
}
