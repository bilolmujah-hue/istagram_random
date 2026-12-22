import { useEffect, useSyncExternalStore } from "react";

export type Face = { username: string; avatar: string | null };
/** Tanlash sahnasi: aralashish, sekinlashish, trubadan chiqish, ochilish. */
export type Phase = "gather" | "mix" | "slow" | "exit" | "open";
export const SHOW: Record<Phase, number> = { gather: 0, mix: 900, slow: 3500, exit: 4900, open: 6300 };
export const SHOW_END = 8300;

/** Butun ilovada bitta baraban bor; ekranlar faqat uning holati va joyini aytadi. */
export type Stage = {
  mode: "idle" | "collect" | "spin" | "won"; cy: number; r: number; visible: boolean; count: number;
  faces: Face[]; winner: Face | null; phase: Phase; phaseAt: number;
};
let current: Stage = { mode: "idle", cy: 0.24, r: 0.33, visible: false, count: 32, faces: [], winner: null, phase: "gather", phaseAt: 0 };
const listeners = new Set<() => void>();
export const getStage = () => current;
function setStage(next: Partial<Stage>) {
  current = { ...current, ...next };
  listeners.forEach((l) => l());
}
export const setPhase = (phase: Phase) => setStage({ phase, phaseAt: performance.now() });
export const useStage = () =>
  useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, getStage);

/** Yig'ishda kelgan odamlar: avval chip bo'lib uchadi, keyin sharga aylanib barabanga tushadi. */
export const arriving: Face[] = [];
const droppers = new Set<(f: Face) => void>();
export const onDrop = (f: (face: Face) => void) => { droppers.add(f); return () => { droppers.delete(f); }; };
export const drop = (face: Face) => droppers.forEach((f) => f(face));

export const isWide = (w: number, h: number) => w >= 900 && h >= 480;
/** Barabanning ekrandagi markazi va radiusi (px). Keng ekranda shar chapda, karta o'ngda (styles.css dagi .page bilan bir xil o'lcham). */
export function place(s: Pick<Stage, "cy" | "r" | "mode">, w: number, h: number, safeTop: number) {
  if (!isWide(w, h)) return { cx: w / 2, cy: s.cy * h + safeTop * 0.45, r: s.r * Math.min(w, h * 0.62) };
  const free = w - (w >= 1600 ? 580 : 540) - Math.max(76, w * 0.06);
  const r = Math.min(free * 0.37, h * 0.34);
  // Tanlashda pastidagi truba ham sig'sin
  return s.mode === "spin" ? { cx: free / 2, cy: h * 0.37 + safeTop * 0.3, r: r * 0.82 } : { cx: free / 2, cy: h * 0.47 + safeTop * 0.3, r };
}

export const MAX_BALLS = 80;
type Extra = { visible?: boolean; count?: number; faces?: Face[]; winner?: Face | null };
/** cy: ekran balandligidan ulush, r: eng tor tomondan ulush, count: tanlovdagi odamlar soni. */
export function useDrum(mode: Stage["mode"], cy: number, r: number, { visible = true, count = 32, faces, winner = null }: Extra = {}) {
  useEffect(() => {
    setStage({ mode, cy, r, visible, count: Math.min(MAX_BALLS, count), winner, ...(faces && { faces: faces.slice(0, MAX_BALLS) }) });
  }, [mode, cy, r, visible, count, faces?.length, winner?.username]);
}
/** Ro'yxat sahifalari uchun tekis fon: yopishib turadigan sarlavha ajralib qolmaydi. */
export function useFlatBackground() {
  useEffect(() => {
    document.documentElement.dataset.flat = "";
    return () => { delete document.documentElement.dataset.flat; };
  }, []);
}
export const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
