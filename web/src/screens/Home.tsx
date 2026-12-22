import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ErrorView, Skeletons, useToast } from "../components/ui";
import { api, errorOf, type Analysis, type AppErr, type Me } from "../lib/api";
import { date, num } from "../lib/format";
import { useGet } from "../lib/hooks";
import { useDrum } from "../lib/stage";
import { haptic } from "../lib/tg";

const STATUS = { queued: "Boshlanmoqda", collecting: "Yig‘ilmoqda", sorting: "Saralanmoqda", done: "", failed: "Xato" };

export function AnalysisLine({ a }: { a: Analysis }) {
  const active = ["queued", "collecting", "sorting"].includes(a.status);
  return (
    <Link to={`/a/${a.id}`} className="flex min-h-[72px] items-center gap-4 py-3">
      <span aria-hidden className="size-3 shrink-0 rounded-full" style={{ background: a.status === "failed" ? "var(--danger)" : active ? "var(--turquoise)" : "var(--saffron)" }} />
      <span className="min-w-0 flex-1">
        <span className="block truncate font-semibold">{a.owner_username ? `@${a.owner_username}` : `/${a.shortcode}`}</span>
        <span className="block text-sm text-muted">{date(a.created_at)}</span>
      </span>
      <span className="shrink-0 text-right text-[15px] font-semibold">
        {a.status === "done" ? `${num(a.loaded_count)} komment` : <span className={a.status === "failed" ? "text-danger" : "text-turquoise-ink"}>{STATUS[a.status]}</span>}
      </span>
    </Link>
  );
}

export function Home() {
  useDrum("idle", 0.215, 0.3);
  const me = useGet<Me>("/me");
  const recent = useGet<Analysis[]>("/analyses?limit=3");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<AppErr | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const go = useNavigate();
  const toast = useToast();

  async function start(link: string) {
    if (!link.trim()) {
      input.current?.focus();
      setError({ code: "empty", title: "Havola kiritilmagan", message: "Instagram post yoki reel havolasini qo‘ying.", action: "new_link" });
      return;
    }
    setBusy(true);
    setError(null);
    haptic.tap();
    try {
      go(`/a/${(await api<Analysis>("/analyses", "POST", { url: link })).id}`);
    } catch (e) {
      haptic.error();
      setError(errorOf(e));
      setBusy(false);
    }
  }
  async function paste() {
    haptic.tap();
    try {
      const text = (await navigator.clipboard.readText()).trim();
      if (!text) throw new Error();
      setUrl(text);
      setError(null);
    } catch {
      input.current?.focus();
      toast("Maydonni bosib turing va «Qo‘yish»ni tanlang");
    }
  }

  if (me.error && ["auth", "blocked", "bot_missing"].includes(me.error.code)) {
    return <main className="page"><ErrorView error={me.error} onRetry={me.reload} /></main>;
  }
  return (
    <main className="page">
      <div aria-hidden style={{ height: "calc(39svh - var(--safe-top))" }} />
      <h1 className="text-[clamp(24px,7vw,36px)]">G‘olib kommentlar ichida</h1>
      <p className="mt-2.5 text-muted">Post yoki reel havolasini qo‘ying, g‘olibni adolatli tanlab beramiz.</p>
      <form className="mt-5" onSubmit={(e: FormEvent) => { e.preventDefault(); void start(url); }}>
        <div className={`flex items-center rounded-[20px] border-[1.5px] bg-surface p-1.5 focus-within:border-turquoise ${error ? "border-danger" : "border-line"}`}>
          <input ref={input} aria-label="Instagram havolasi" aria-invalid={Boolean(error)} className="h-12 min-w-0 flex-1 bg-transparent px-3 outline-none placeholder:text-muted"
            placeholder="instagram.com/reel/…" inputMode="url" autoComplete="off" autoCapitalize="none" value={url} maxLength={2000}
            onChange={(e) => { setUrl(e.target.value); setError(null); }} />
          {url ? <button type="button" aria-label="Tozalash" className="size-12 rounded-2xl text-2xl text-muted" onClick={() => { setUrl(""); input.current?.focus(); }}>×</button>
            : <button type="button" className="h-12 rounded-2xl bg-surface-2 px-4 font-semibold" onClick={paste}>📋 Qo‘yish</button>}
        </div>
        {error && <p role="alert" className="mt-3 text-[15px]"><b className="text-danger">{error.title}.</b> {error.message}</p>}
        <button className="key key-main mt-4 w-full" disabled={busy}>{busy ? "Tekshirilmoqda…" : "Boshlash"}</button>
      </form>
      {me.data && <p className="mt-4 text-center text-sm text-muted">Bugun {num(me.data.daily_limit)} tahlildan {num(me.data.used_today)} tasi ishlatildi</p>}

      <section className="mt-8">
        <div className="flex items-center justify-between">
          <h2 className="text-lg">Oxirgi tahlillar</h2>
          <Link to="/history" className="link">Tarix</Link>
        </div>
        {recent.error ? <p className="py-4 text-muted">{recent.error.message} <button className="link" onClick={recent.reload}>Qayta urinish</button></p>
          : !recent.data ? <Skeletons count={2} />
          : recent.data.length === 0 ? <p className="py-3 text-muted">Hozircha bo‘sh. Birinchi havolangizni qo‘ying.</p>
          : <div className="rows">{recent.data.map((a) => <AnalysisLine key={a.id} a={a} />)}</div>}
      </section>
      {me.data?.is_admin && <Link to="/admin" className="key mt-6">Admin paneli</Link>}
    </main>
  );
}
