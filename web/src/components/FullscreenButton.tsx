import { useLocation } from "react-router-dom";
import { toggleFullscreen, useFullscreen } from "../lib/fullscreen";
import { toggleSound, useSound } from "../lib/sound";
import { haptic } from "../lib/tg";

const icon = { width: 20, height: 20, viewBox: "0 0 20 20", fill: "none", stroke: "currentColor", strokeWidth: 2.2, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true } as const;

function FullscreenButton() {
  const { supported, active } = useFullscreen();
  if (!supported) return null;
  const label = active ? "Kichraytirish" : "To‘liq ekran";
  return (
    <button aria-label={label} title={label} onClick={() => { haptic.tap(); toggleFullscreen(); }}>
      <svg {...icon}><path d={active ? "M7.5 2v5.5H2M12.5 2v5.5H18M7.5 18v-5.5H2M12.5 18v-5.5H18" : "M2 7V2h5M18 7V2h-5M2 13v5h5M18 13v5h-5"} /></svg>
    </button>
  );
}

function SoundButton() {
  const on = useSound();
  const label = on ? "Ovozni o‘chirish" : "Ovozni yoqish";
  return (
    <button aria-label={label} aria-pressed={on} title={label} onClick={() => { haptic.tap(); toggleSound(); }}>
      <svg {...icon}><path d={`M3 7.5h3l4-3.5v12l-4-3.5H3z${on ? "M13 7.2a4 4 0 0 1 0 5.6M15.3 4.8a7.4 7.4 0 0 1 0 10.4" : "M13.5 8l4 4M17.5 8l-4 4"}`} /></svg>
    </button>
  );
}

/** O'ng yuqori burchak. Ovoz tugmasi faqat animatsiyali ekranlarda. */
export function Corner() {
  const stage = /^\/[ad]\/[^/]+\/?$/.test(useLocation().pathname);
  return <div className="corner">{stage && <SoundButton />}<FullscreenButton /></div>;
}
