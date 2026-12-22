import { toggleFullscreen, useFullscreen } from "../lib/fullscreen";
import { haptic } from "../lib/tg";

export function FullscreenButton() {
  const { supported, active } = useFullscreen();
  if (!supported) return null;
  return (
    <button className="corner" aria-label={active ? "Kichraytirish" : "To‘liq ekran"} title={active ? "Kichraytirish" : "To‘liq ekran"}
      onClick={() => { haptic.tap(); toggleFullscreen(); }}>
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d={active ? "M7.5 2v5.5H2M12.5 2v5.5H18M7.5 18v-5.5H2M12.5 18v-5.5H18" : "M2 7V2h5M18 7V2h-5M2 13v5h5M18 13v5h-5"} />
      </svg>
    </button>
  );
}
