import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, errorOf, type Analysis, type AppErr, type Draw, type Filters, type Mode } from "../lib/api";
import { num } from "../lib/format";
import { haptic } from "../lib/tg";
import { Sheet, Stepper, Toggle, useToast } from "./ui";

type Form = Omit<Filters, "keywords" | "exclude_usernames" | "max_likes" | "unique_people"> & { keywords: string; exclude_usernames: string };
const list = (s: string) => s.split(/[,\n]/).map((x) => x.trim()).filter(Boolean);
const START: Form = {
  winners: 1, reserves: 0, exclude_owner: false, owner_username: "", keywords: "", min_mentions: 0, min_likes: 0, exclude_usernames: "",
};
const toFilters = (f: Form) => ({
  ...f, exclude_owner: f.exclude_owner && Boolean(f.owner_username.trim()), keywords: list(f.keywords),
  exclude_usernames: f.exclude_usernames.split(/[\s,]+/).filter(Boolean),
});

export function FiltersSheet({ analysis, mode, open, onClose }: { analysis: Analysis; mode: Exclude<Mode, "top_likes">; open: boolean; onClose: () => void }) {
  const key = `ir:filters:${analysis.shortcode}:${mode}`;
  const [form, setForm] = useState<Form>(() => {
    const base = { ...START, owner_username: analysis.owner_username ?? "" };
    try {
      const { unique_people: _, ...saved } = JSON.parse(localStorage.getItem(key) ?? "{}");
      return { ...base, ...saved };
    } catch { return base; }
  });
  const [more, setMore] = useState(() => JSON.stringify({ ...form, winners: 1, reserves: 0, owner_username: "" }) !== JSON.stringify(START));
  const [count, setCount] = useState<{ people: number; comments: number } | null>(null);
  const [error, setError] = useState<AppErr | null>(null);
  const [busy, setBusy] = useState(false);
  const go = useNavigate();
  const toast = useToast();
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));
  const body = JSON.stringify({ mode, filters: toFilters(form) });
  // Son faqat filtrga bog'liq, g'oliblar soni o'zgarganda qayta so'ralmaydi
  const countKey = JSON.stringify({ ...toFilters(form), winners: 1, reserves: 0 });

  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(form));
  }, [form]);
  useEffect(() => {
    if (!open) return;
    let alive = true;
    const timer = setTimeout(() => {
      api<{ people: number; comments: number }>(`/analyses/${analysis.id}/count`, "POST", JSON.parse(body))
        .then((c) => alive && (setCount(c), setError(null)), (e) => alive && setError(errorOf(e)));
    }, 250);
    return () => { alive = false; clearTimeout(timer); };
  }, [countKey, open]);

  const need = form.winners + form.reserves;
  const ownerMissing = form.exclude_owner && !form.owner_username.trim();
  const problem = ownerMissing ? "Post egasining username’ini yozing."
    : count && count.people === 0 ? "Bu shartlarga hech kim mos kelmadi. Shartlarni yumshating."
    : count && need > count.people ? `${need} kishi kerak, mos ishtirokchi esa ${num(count.people)} ta. Sonini kamaytiring.` : null;

  async function start() {
    setBusy(true);
    haptic.heavy();
    try {
      const draw = await api<Draw>(`/analyses/${analysis.id}/draws`, "POST", JSON.parse(body));
      onClose();
      go(`/d/${draw.id}`, { state: { reel: draw.reel } });
    } catch (e) {
      toast(errorOf(e).message, true);
      setBusy(false);
    }
  }

  return (
    <Sheet open={open} onClose={onClose} title={mode === "random" ? "Random g‘olib" : "Layk yig‘maganlardan"} footer={
      <>
        <p aria-live="polite" className="mb-3 flex items-baseline justify-between gap-3">
          <span className="text-muted">Mos ishtirokchilar</span>
          <span className="font-display text-xl font-bold tabular-nums" data-testid="count">{count ? num(count.people) : "…"}</span>
        </p>
        {(problem || error) && <p role="alert" className="mb-3 text-[15px] font-medium text-danger">{problem ?? error?.message}</p>}
        <button className="key key-main w-full" disabled={busy || !count || Boolean(problem)} onClick={start}>{busy ? "Tanlanmoqda…" : "🎲 G‘olibni tanlash"}</button>
      </>
    }>
      <div className="rows">
        <Stepper label="G‘oliblar soni" value={form.winners} min={1} max={10} onChange={(v) => set("winners", v)} />
        <Stepper label="Zaxira g‘oliblar" value={form.reserves} min={0} max={5} onChange={(v) => set("reserves", v)} />
        <p className="flex min-h-[64px] flex-col justify-center py-2"><span className="font-semibold">Bir odam, bitta imkoniyat</span><span className="text-sm text-muted">1000 marta yozgan ham, 1 marta yozgan ham teng</span></p>
        <button className="link w-full justify-between" style={{ minHeight: 60 }} aria-expanded={more} onClick={() => setMore(!more)}>
          Qo‘shimcha shartlar <span aria-hidden className={`text-xl transition-transform ${more ? "rotate-180" : ""}`}>⌄</span>
        </button>
      </div>
      {more && (
        <div className="rows border-t border-line">
          <div>
            <Toggle label="Post egasini chiqarib tashlash" value={form.exclude_owner} onChange={(v) => set("exclude_owner", v)} />
            {form.exclude_owner && <input className="field mb-4" aria-label="Post egasining username’i" placeholder="Post egasi, masalan: ali_uz" autoCapitalize="none" autoCorrect="off" maxLength={100}
              value={form.owner_username} onChange={(e) => set("owner_username", e.target.value)} />}
          </div>
          <Stepper label="Kamida nechta @belgilash" value={form.min_mentions} min={0} max={20} onChange={(v) => set("min_mentions", v)} />
          {mode === "random" && (
            <label className="flex min-h-[68px] items-center justify-between gap-4 font-semibold">Minimal layk
              <input className="field text-right" style={{ width: 110, minHeight: 44 }} inputMode="numeric" value={form.min_likes || ""} placeholder="0"
                onChange={(e) => set("min_likes", Math.min(9_999_999, Number(e.target.value.replace(/\D/g, "")) || 0))} />
            </label>
          )}
          <label className="block py-4 font-semibold">Kalit so‘z
            <input className="field mt-2 font-normal" placeholder="qatnashaman, ishtirok" value={form.keywords} maxLength={500} onChange={(e) => set("keywords", e.target.value)} />
            <span className="mt-1.5 block text-sm font-normal text-muted">Vergul bilan ajrating. Birortasi bo‘lsa yetarli.</span>
          </label>
          <label className="block py-4 font-semibold">Qatnashmaydiganlar
            <input className="field mt-2 font-normal" placeholder="@user1, @user2" autoCapitalize="none" autoCorrect="off" value={form.exclude_usernames} maxLength={3000}
              onChange={(e) => set("exclude_usernames", e.target.value)} />
          </label>
        </div>
      )}
    </Sheet>
  );
}
