import { useSyncExternalStore } from "react";
import { inTelegram, tg } from "./tg";

/** Foydalanuvchi o'zi chiqqan bo'lsa, sahifa yangilanganda ham majburan qaytarmaymiz. */
const LEFT = "ir:left-fullscreen";
const listeners = new Set<() => void>();
let supported = false;
const notify = () => listeners.forEach((l) => l());
const subscribe = (l: () => void) => { listeners.add(l); return () => listeners.delete(l); };

export function setupFullscreen() {
  const app = tg();
  if (!app || !inTelegram() || !app.isVersionAtLeast("8.0") || !app.requestFullscreen) return;
  supported = true;
  let was = Boolean(app.isFullscreen);
  app.onEvent("fullscreenChanged", () => {
    const now = Boolean(app.isFullscreen);
    if (was && !now) sessionStorage.setItem(LEFT, "1");
    if (now) sessionStorage.removeItem(LEFT);
    was = now;
    notify();
  });
  app.onEvent("fullscreenFailed", (e) => {
    // Oddiy (expand) holatda qolamiz; qurilma umuman bilmasa tugma ham kerak emas
    if (e?.error === "UNSUPPORTED") supported = false;
    notify();
  });
  if (!was && !sessionStorage.getItem(LEFT)) attempt(() => app.requestFullscreen!());
}

function attempt(action: () => void) {
  try { action(); } catch { supported = false; notify(); }
}

export function toggleFullscreen() {
  const app = tg();
  if (app) attempt(() => (app.isFullscreen ? app.exitFullscreen!() : app.requestFullscreen!()));
}

export function useFullscreen() {
  return {
    supported: useSyncExternalStore(subscribe, () => supported),
    active: useSyncExternalStore(subscribe, () => Boolean(tg()?.isFullscreen)),
  };
}
