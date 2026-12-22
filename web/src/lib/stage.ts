import { useEffect, useSyncExternalStore } from "react";

/** Butun ilovada bitta 3D baraban bor; ekranlar faqat uning holati va joyini aytadi. */
export type Stage = { mode: "idle" | "collect" | "spin"; cy: number; r: number; visible: boolean; count: number };
let current: Stage = { mode: "idle", cy: 0.24, r: 0.33, visible: false, count: 32 };
const listeners = new Set<() => void>();
export const getStage = () => current;
export function setStage(next: Stage) {
  current = next;
  listeners.forEach((l) => l());
}
export const useStage = () =>
  useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, getStage);

export const isWide = (w: number, h: number) => w >= 900 && h >= 480;
/** Barabanning ekrandagi markazi va radiusi (px). Keng ekranda u butun sahnani egallaydi, kontent ichida turadi. */
export function place(s: Stage, w: number, h: number, safeTop: number) {
  if (!isWide(w, h)) return { cy: s.cy * h + safeTop * 0.45, r: s.r * Math.min(w, h * 0.62) };
  return s.mode === "collect" ? { cy: h * 0.36, r: h * 0.28 } : { cy: h * 0.5, r: h * 0.56 };
}

export const MAX_BALLS = 100;
/** cy: ekran balandligidan ulush, r: eng tor tomondan ulush, count: shardagi kommentlar soni. */
export function useDrum(mode: Stage["mode"], cy: number, r: number, visible = true, count = 32) {
  useEffect(() => setStage({ mode, cy, r, visible, count: Math.min(MAX_BALLS, count) }), [mode, cy, r, visible, count]);
}
/** Ro'yxat sahifalari uchun tekis fon: yopishib turadigan sarlavha ajralib qolmaydi. */
export function useFlatBackground() {
  useEffect(() => {
    document.documentElement.dataset.flat = "";
    return () => { delete document.documentElement.dataset.flat; };
  }, []);
}
export const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
