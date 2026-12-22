import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api, errorOf, type AppErr } from "./api";
import { isWide } from "./stage";

/** GET so'rov: yuklanish, xato va qayta urinish holatlari bilan. */
export function useGet<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<AppErr | null>(null);
  const [round, setRound] = useState(0);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    setError(null);
    api<T>(path).then((d) => alive && setData(d), (e) => alive && setError(errorOf(e)));
    return () => { alive = false; };
  }, [path, round]);
  return { data, error, setData, reload: useCallback(() => setRound((r) => r + 1), []) };
}

/** Pastga aylantirganda davomini yuklaydigan ro'yxat. */
export function usePaged<T>(build: (offset: number) => string, key: string, pick: (r: unknown) => T[], size: number) {
  const [items, setItems] = useState<T[] | null>(null);
  const [error, setError] = useState<AppErr | null>(null);
  const [end, setEnd] = useState(false);
  const state = useRef({ busy: false, offset: 0, version: 0 });
  const load = useCallback(async () => {
    const s = state.current;
    if (s.busy) return;
    s.busy = true;
    const version = s.version;
    setError(null);
    try {
      const page = pick(await api<unknown>(build(s.offset)));
      if (version !== s.version) return;
      setItems((old) => (s.offset === 0 ? page : [...(old ?? []), ...page]));
      s.offset += page.length;
      setEnd(page.length < size);
    } catch (e) {
      if (version === s.version) setError(errorOf(e));
    } finally {
      if (version === s.version) s.busy = false;
    }
  }, [key]);
  useEffect(() => {
    const s = state.current;
    s.version++;
    s.busy = false;
    s.offset = 0;
    setItems(null);
    setEnd(false);
    void load();
  }, [load]);
  const sentinel = useCallback((node: HTMLElement | null) => {
    if (!node) return;
    const observer = new IntersectionObserver((e) => e[0].isIntersecting && void load(), { rootMargin: "400px" });
    observer.observe(node);
    return () => observer.disconnect();
  }, [load, items?.length]);
  return { items, error, end, load, sentinel };
}

const onResize = (l: () => void) => { addEventListener("resize", l); return () => removeEventListener("resize", l); };
export const useWide = () => useSyncExternalStore(onResize, () => isWide(innerWidth, innerHeight));
