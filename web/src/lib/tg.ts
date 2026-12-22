type Haptic = {
  impactOccurred(style: "light" | "medium" | "heavy" | "rigid" | "soft"): void;
  notificationOccurred(type: "error" | "success" | "warning"): void;
  selectionChanged(): void;
};
type Inset = { top: number; bottom: number; left: number; right: number };
type WebApp = {
  initData: string;
  colorScheme: "light" | "dark";
  ready(): void;
  expand(): void;
  close(): void;
  isVersionAtLeast(v: string): boolean;
  setHeaderColor(c: string): void;
  setBackgroundColor(c: string): void;
  setBottomBarColor?(c: string): void;
  disableVerticalSwipes?(): void;
  isFullscreen?: boolean;
  requestFullscreen?(): void;
  exitFullscreen?(): void;
  safeAreaInset?: Inset;
  contentSafeAreaInset?: Inset;
  onEvent(e: string, cb: (data?: { error?: string }) => void): void;
  openLink(url: string): void;
  openTelegramLink(url: string): void;
  HapticFeedback: Haptic;
  BackButton: { show(): void; hide(): void; onClick(cb: () => void): void; offClick(cb: () => void): void };
};
declare global {
  interface Window { Telegram?: { WebApp?: WebApp } }
}

export const tg = () => window.Telegram?.WebApp;
export const inTelegram = () => Boolean(tg()?.initData);

export function loadTelegram(): Promise<void> {
  return new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = "https://telegram.org/js/telegram-web-app.js";
    script.onload = script.onerror = () => resolve();
    setTimeout(resolve, 8000);
    document.head.append(script);
  });
}

/** Telegram tugmalari (yopish, menyu) egallagan joy. Fullscreen'da o'zgaradi. */
export const insets = { top: 0 };
function applyInsets() {
  const { safeAreaInset: a, contentSafeAreaInset: c } = tg()!;
  for (const side of ["top", "bottom", "left", "right"] as const) {
    const value = (a?.[side] ?? 0) + (c?.[side] ?? 0);
    document.documentElement.style.setProperty(`--inset-${side}`, `${value}px`);
    if (side === "top") insets.top = value;
  }
}

export function setupTelegram() {
  const app = tg();
  const applyTheme = () => {
    const scheme = inTelegram() ? app!.colorScheme : matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
    document.documentElement.dataset.theme = scheme;
    const color = scheme === "light" ? "#e4ebfb" : "#0a1240";
    if (inTelegram() && app!.isVersionAtLeast("6.9")) {
      app!.setHeaderColor(color);
      app!.setBackgroundColor(color);
      if (app!.isVersionAtLeast("7.10")) app!.setBottomBarColor?.(color);
    }
  };
  applyTheme();
  if (!app || !inTelegram()) return;
  app.ready();
  app.expand();
  if (app.isVersionAtLeast("7.7")) app.disableVerticalSwipes?.();
  app.onEvent("themeChanged", applyTheme);
  applyInsets();
  for (const event of ["safeAreaChanged", "contentSafeAreaChanged", "fullscreenChanged"]) app.onEvent(event, applyInsets);
}

const can = () => inTelegram() && tg()!.isVersionAtLeast("6.1");
export const haptic = {
  tap: () => can() && tg()!.HapticFeedback.impactOccurred("light"),
  heavy: () => can() && tg()!.HapticFeedback.impactOccurred("heavy"),
  tick: () => can() && tg()!.HapticFeedback.selectionChanged(),
  success: () => can() && tg()!.HapticFeedback.notificationOccurred("success"),
  error: () => can() && tg()!.HapticFeedback.notificationOccurred("error"),
};

export function openLink(url: string) {
  if (inTelegram()) tg()!.openLink(url);
  else window.open(url, "_blank", "noopener");
}

export async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.cssText = "position:fixed;opacity:0";
    document.body.append(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  }
}
