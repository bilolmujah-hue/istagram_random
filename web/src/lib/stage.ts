import { useEffect, useSyncExternalStore } from "react";

/** Butun ilovada bitta 3D baraban bor; ekranlar faqat uning holati va joyini aytadi. */
export type Stage = { mode: "idle" | "collect" | "spin"; cy: number; r: number; visible: boolean };
let current: Stage = { mode: "idle", cy: 0.24, r: 0.33, visible: false };
const listeners = new Set<() => void>();
export const getStage = () => current;
export function setStage(next: Stage) {
  current = next;
  listeners.forEach((l) => l());
}
export const useStage = () =>
  useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, getStage);

/** cy: ekran balandligidan ulush, r: eng tor tomondan ulush. */
export function useDrum(mode: Stage["mode"], cy: number, r: number, visible = true) {
  useEffect(() => setStage({ mode, cy, r, visible }), [mode, cy, r, visible]);
}
/** Ro'yxat sahifalari uchun tekis fon: yopishib turadigan sarlavha ajralib qolmaydi. */
export function useFlatBackground() {
  useEffect(() => {
    document.documentElement.dataset.flat = "";
    return () => { delete document.documentElement.dataset.flat; };
  }, []);
}
export const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
