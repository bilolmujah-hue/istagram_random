import { AnimatePresence, motion } from "framer-motion";
import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import type { AppErr } from "../lib/api";
import { num } from "../lib/format";
import { haptic, tg } from "../lib/tg";

type Toast = { id: number; text: string; bad?: boolean };
const ToastContext = createContext<(text: string, bad?: boolean) => void>(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast | null>(null);
  const show = useCallback((text: string, bad = false) => {
    setToast({ id: Date.now(), text, bad });
    if (bad) haptic.error();
  }, []);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), toast.bad ? 5000 : 3000);
    return () => clearTimeout(timer);
  }, [toast]);
  return (
    <ToastContext value={show}>
      {children}
      <div role="status" className="pointer-events-none fixed inset-x-4 z-50 flex justify-center" style={{ bottom: "calc(24px + var(--safe-bottom))" }}>
        <AnimatePresence>
          {toast && (
            <motion.p key={toast.id} initial={{ y: 30, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ opacity: 0 }}
              className={`max-w-[480px] rounded-2xl px-5 py-3.5 text-center font-semibold shadow-2xl ${toast.bad ? "bg-[#7a1626] text-white" : "bg-ink text-bg"}`}>
              {toast.text}
            </motion.p>
          )}
        </AnimatePresence>
      </div>
    </ToastContext>
  );
}

/** Rasm bo'lmasa: ismning birinchi harfi yozilgan shar. */
export function Avatar({ src, name, size = 44 }: { src: string | null; name: string; size?: number }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [src]);
  const tone = ["#ffb726", "#26d0ce", "#7f9bff"][(name.charCodeAt(0) + name.length) % 3];
  const letter = (name.replace(/^[._]+/, "")[0] ?? "?").toUpperCase();
  return src && !failed ? (
    <img src={src} alt="" width={size} height={size} loading="lazy" decoding="async" onError={() => setFailed(true)}
      className="shrink-0 rounded-full object-cover" style={{ width: size, height: size }} />
  ) : (
    <span aria-hidden className="font-display grid shrink-0 place-items-center rounded-full font-bold text-night" style={{
      width: size, height: size, fontSize: size * 0.4,
      background: `radial-gradient(circle at 34% 24%, #fff 0 3%, ${tone} 38%, color-mix(in srgb, ${tone} 62%, #0a1240) 100%)`,
    }}>{letter}</span>
  );
}

export function ErrorView({ error, onRetry, compact }: { error: AppErr; onRetry?: () => void; compact?: boolean }) {
  const go = useNavigate();
  const action = error.action === "reopen" ? { label: "Ilovani yopish", run: () => tg()?.close() }
    : error.action === "retry" && onRetry ? { label: "Qayta urinish", run: onRetry }
    : { label: "Bosh sahifa", run: () => go("/") };
  return (
    <div role="alert" className={`flex flex-col items-center text-center ${compact ? "py-10" : "my-auto py-16"}`}>
      <div aria-hidden className="mb-6 grid size-20 place-items-center rounded-full text-4xl font-bold text-night shadow-xl"
        style={{ background: "radial-gradient(circle at 34% 24%, #fff 0 4%, #ff9d8a 40%, #7a1626 110%)" }}>!</div>
      <h2 className="text-2xl">{error.title}</h2>
      <p className="mt-3 max-w-[34ch] text-muted">{error.message}</p>
      <button className="key mt-7" onClick={action.run}>{action.label}</button>
    </div>
  );
}

export function Empty({ title, text, children }: { title: string; text: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center py-14 text-center">
      <div aria-hidden className="mb-5 size-16 rounded-full border-2 border-dashed border-muted/60" />
      <h2 className="text-xl">{title}</h2>
      <p className="mt-2 max-w-[34ch] text-muted">{text}</p>
      {children && <div className="mt-6">{children}</div>}
    </div>
  );
}

export const Skeletons = ({ count = 5, height = 64 }: { count?: number; height?: number }) => (
  <div aria-label="Yuklanmoqda" className="space-y-3 py-2">
    {Array.from({ length: count }, (_, i) => <div key={i} className="skeleton" style={{ height, opacity: 1 - i * 0.15 }} />)}
  </div>
);

export function Sheet({ open, onClose, title, children, footer }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode;
}) {
  const id = useId();
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const before = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = "";
      removeEventListener("keydown", onKey);
      before?.focus();
    };
  }, [open]);
  // body'ga chiqariladi: panelning backdrop-filter'i fixed oynani ichiga qamab qo'yadi
  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-40 flex items-end justify-center wide:items-center bg-[#050a28]/70" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          onClick={(e) => e.target === e.currentTarget && onClose()}>
          <motion.div ref={panel} tabIndex={-1} role="dialog" aria-modal aria-labelledby={id}
            initial={{ y: "100%" }} animate={{ y: 0 }} exit={{ y: "100%" }} transition={{ type: "spring", damping: 34, stiffness: 340 }}
            className="flex max-h-[min(88svh,calc(100svh-var(--safe-top)-12px))] w-full max-w-[560px] flex-col rounded-t-[30px] wide:rounded-[30px] bg-surface shadow-[0_-20px_60px_rgb(0_0_0/.4)] outline-none">
            <div className="flex items-center justify-between py-3 pr-3 pl-6">
              <h2 id={id} className="text-xl">{title}</h2>
              <button aria-label="Yopish" className="grid size-11 place-items-center rounded-full text-2xl text-muted" onClick={onClose}>×</button>
            </div>
            <div className="overflow-y-auto px-6 pb-4">{children}</div>
            {footer && <div className="border-t border-line px-6 pt-4" style={{ paddingBottom: "calc(20px + var(--safe-bottom))" }}>{footer}</div>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export function Stepper({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  const set = (v: number) => { haptic.tick(); onChange(Math.min(max, Math.max(min, v))); };
  const button = "grid size-11 place-items-center rounded-full bg-surface-2 text-2xl leading-none font-bold disabled:opacity-35";
  return (
    <div className="flex min-h-[64px] items-center justify-between gap-3" role="group" aria-label={label}>
      <span className="font-semibold">{label}</span>
      <div className="flex items-center gap-1">
        <button className={button} aria-label={`${label}: kamaytirish`} disabled={value <= min} onClick={() => set(value - 1)}>−</button>
        <output className="font-display w-12 text-center text-lg font-bold tabular-nums">{num(value)}</output>
        <button className={button} aria-label={`${label}: oshirish`} disabled={value >= max} onClick={() => set(value + 1)}>+</button>
      </div>
    </div>
  );
}

export function Toggle({ label, hint, value, onChange }: { label: string; hint?: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <button role="switch" aria-checked={value} className="flex min-h-[64px] w-full items-center justify-between gap-4 py-2 text-left"
      onClick={() => { haptic.tick(); onChange(!value); }}>
      <span><span className="block font-semibold">{label}</span>{hint && <span className="block text-sm text-muted">{hint}</span>}</span>
      <span className={`relative h-8 w-14 shrink-0 rounded-full transition-colors ${value ? "bg-turquoise" : "bg-muted/45"}`}>
        <span className={`absolute top-1 left-1 size-6 rounded-full bg-white shadow transition-transform ${value ? "translate-x-6" : ""}`} />
      </span>
    </button>
  );
}
