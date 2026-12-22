import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { FiltersSheet } from "../components/FiltersSheet";
import { ErrorView, Sheet, Skeletons, useToast } from "../components/ui";
import { api, errorOf, type Analysis, type AppErr, type Draw } from "../lib/api";
import { clock, date, num, short } from "../lib/format";
import { useDrum } from "../lib/stage";
import { haptic, openLink } from "../lib/tg";

const isActive = (a: Analysis) => a.status === "queued" || a.status === "collecting" || a.status === "sorting";

function useAnalysis(id: string) {
  const [data, setData] = useState<Analysis | null>(null);
  const [error, setError] = useState<AppErr | null>(null);
  const [round, setRound] = useState(0);
  useEffect(() => {
    let alive = true;
    let timer = 0;
    const tick = async () => {
      clearTimeout(timer);
      // Ilova yashirin bo'lsa so'ramaymiz: shunda bot "tayyor" xabarini yuboradi
      if (document.hidden) return;
      try {
        const next = await api<Analysis>(`/analyses/${id}`);
        if (!alive) return;
        setData(next);
        setError(null);
        if (isActive(next)) timer = window.setTimeout(tick, 1200);
      } catch (e) {
        if (!alive) return;
        const info = errorOf(e);
        setError(info);
        if (info.code === "offline" || info.code === "internal") timer = window.setTimeout(tick, 3000);
      }
    };
    void tick();
    const onShow = () => !document.hidden && void tick();
    document.addEventListener("visibilitychange", onShow);
    return () => { alive = false; clearTimeout(timer); document.removeEventListener("visibilitychange", onShow); };
  }, [id, round]);
  return { data, error, retry: () => setRound((r) => r + 1) };
}

export function AnalysisScreen() {
  const id = useParams().id!;
  const { data, error, retry } = useAnalysis(id);
  if (!data) return error ? <main className="page"><ErrorView error={error} onRetry={retry} /></main> : <main className="page"><div className="mt-[34svh] wide:mt-0"><Skeletons count={4} height={80} /></div></main>;
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div className={`grid w-full justify-items-center ${isActive(data) ? "low" : ""}`} key={isActive(data) ? "wait" : data.status} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
        {isActive(data) ? <Waiting a={data} offline={Boolean(error)} /> : data.status === "failed" ? <Failed a={data} /> : <Panel a={data} />}
      </motion.div>
    </AnimatePresence>
  );
}

const STEPS = ["Havola tekshirilmoqda", "Kommentlar yig‘ilmoqda", "Saralanmoqda", "Tayyor"];
const LINES = [
  "Har bir komment barabanga bittadan tushyapti",
  "Odatda bir daqiqaga ham bormaydi",
  "Tanlov serverda o‘tadi, natijani hech kim o‘zgartira olmaydi",
  "Bir odam 100 marta yozsa ham, imkoniyati bitta bo‘ladi",
  "Ilovani yopsangiz ham ish davom etadi",
  "Tayyor bo‘lganda bot sizga yozadi",
  "Har bir urinish raqamlanadi va tarixda qoladi",
];

function Waiting({ a, offline }: { a: Analysis; offline: boolean }) {
  useDrum("collect", 0.33, 0.33, true, a.max_comments);
  const [seconds, setSeconds] = useState(a.elapsed_seconds);
  const [line, setLine] = useState(0);
  useEffect(() => {
    const started = Date.now() - a.elapsed_seconds * 1000;
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 500);
    const lines = setInterval(() => setLine((l) => (l + 1) % LINES.length), 3800);
    return () => { clearInterval(timer); clearInterval(lines); };
  }, []);
  const step = { queued: 0, collecting: 1, sorting: 2, done: 3, failed: 3 }[a.status];
  return (
    <main className="page justify-end">
      <div className="flex items-end justify-between gap-4">
        <h1 className="text-[clamp(17px,5.1vw,26px)]" aria-live="polite">{STEPS[step]}</h1>
        <span className="font-display text-2xl font-bold text-saffron-ink tabular-nums" aria-label="O‘tgan vaqt">{clock(seconds)}</span>
      </div>
      <p className="mt-1.5 h-6 font-semibold text-turquoise-ink tabular-nums">{a.collected > 0 && `${num(a.collected)} ta komment keldi`}</p>
      <ol className="mt-4 flex gap-1.5">
        {STEPS.map((s, i) => (
          <li key={s} className="flex-1" aria-current={i === step ? "step" : undefined}>
            <span className="relative block h-2 overflow-hidden rounded-full bg-muted/25">
              {i < step && <span className="absolute inset-0 rounded-full bg-saffron" />}
              {i === step && <motion.span className="absolute inset-y-0 w-1/2 rounded-full bg-saffron" animate={{ left: ["-50%", "100%"] }} transition={{ duration: 1.3, repeat: Infinity, ease: "easeInOut" }} />}
            </span>
            <span className={`mt-2 block text-[12px] leading-tight ${i === step ? "font-semibold" : "text-muted"}`}>{["Havola", "Yig‘ish", "Saralash", "Tayyor"][i]}</span>
          </li>
        ))}
      </ol>
      <div className="mt-6 h-[52px]">
        <AnimatePresence mode="wait">
          <motion.p key={offline ? "off" : line} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.25 }}
            className={offline ? "font-semibold text-danger" : "text-muted"}>
            {offline ? "Internet uzildi. Ish serverda davom etyapti, qayta ulanmoqda…" : LINES[line]}
          </motion.p>
        </AnimatePresence>
      </div>
    </main>
  );
}

function useRefresh(a: Analysis) {
  const go = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  return {
    busy,
    run: async () => {
      setBusy(true);
      try {
        go(`/a/${(await api<Analysis>(`/analyses/${a.id}/refresh`, "POST")).id}`, { replace: true });
      } catch (e) {
        toast(errorOf(e).message, true);
      }
      setBusy(false);
    },
  };
}

function Failed({ a }: { a: Analysis }) {
  useDrum("idle", 0.2, 0.3, false);
  const refresh = useRefresh(a);
  return (
    <main className="page">
      <ErrorView error={a.error!} onRetry={refresh.run} />
      <p className="truncate text-center text-sm text-muted">{a.url.replace("https://www.", "")}</p>
    </main>
  );
}

function Panel({ a }: { a: Analysis }) {
  useDrum("idle", 0.17, 0.24, true, a.loaded_count);
  const [sheet, setSheet] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const refresh = useRefresh(a);
  const go = useNavigate();
  const toast = useToast();

  async function top() {
    setBusy(true);
    haptic.tap();
    try {
      go(`/d/${(await api<Draw>(`/analyses/${a.id}/draws`, "POST", { mode: "top_likes" })).id}`);
    } catch (e) {
      toast(errorOf(e).message, true);
      setBusy(false);
    }
  }
  return (
    <main className="page">
      <div aria-hidden className="drum-gap [--gap:31svh]" />
      <h1 className="text-[clamp(28px,8.6vw,40px)] tabular-nums">{a.comments_count === null ? `${num(a.loaded_count)} ta komment` : `Postda ${short(a.comments_count)} komment`}</h1>
      <p className="mt-1.5 text-lg font-semibold text-turquoise-ink">Tanlovga {a.is_newest && "eng yangi "}{num(a.loaded_count)} tasi olindi</p>
      <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-3">
        <div><dt className="text-sm text-muted">Post layklari</dt><dd className="font-display text-lg font-bold tabular-nums">{a.likes_count === null ? "Yashirilgan" : num(a.likes_count)}</dd></div>
        <div><dt className="text-sm text-muted">Alohida odamlar</dt><dd className="font-display text-lg font-bold tabular-nums">{num(a.unique_authors)}</dd></div>
      </dl>
      {a.is_partial ? <Note>Vaqt tugagani uchun kommentlarning bir qismi olindi. Tanlov shular ichidan.</Note>
        : !a.is_truncated && (a.comments_count ?? 0) > a.loaded_count && <p className="mt-3 text-sm text-muted">Farqi: Instagram jami songa javob va yashirin kommentlarni ham qo‘shadi.</p>}

      {a.is_expired ? (
        <div className="mt-7">
          <Note>Kommentlar 7 kundan keyin o‘chirildi. Yangi tanlov uchun postni yangilang.</Note>
          <button className="key key-main mt-4 w-full" disabled={refresh.busy} onClick={refresh.run}>Postni yangilash</button>
        </div>
      ) : (
        <>
          <button className="key key-main mt-7 min-h-[92px]! w-full justify-start! rounded-[26px]! text-left!" onClick={() => { haptic.tap(); setSheet(true); }}>
            <span aria-hidden className="text-[40px] leading-none">🎲</span>
            <span><span className="font-display block text-xl">Random g‘olib</span><span className="block text-[15px] font-medium">Olingan {num(a.loaded_count)} tadan tasodifiy</span></span>
          </button>
          <div className="rows mt-4">
            <button className="flex min-h-[76px] w-full items-center gap-4 text-left" disabled={busy} onClick={top}>
              <span aria-hidden className="w-10 text-center text-[30px]">🏆</span>
              <span className="flex-1"><span className="block text-[17px] font-bold">Eng ko‘p layk yig‘gan</span><span className="block text-[15px] text-muted">Yuklangan {num(a.loaded_count)} ta ichida top 10</span></span>
              <span aria-hidden className="text-2xl text-muted">›</span>
            </button>
            <Link to={`/a/${a.id}/zero`} className="flex min-h-[76px] items-center gap-4">
              <span aria-hidden className="w-10 text-center text-[30px]">💔</span>
              <span className="flex-1"><span className="block text-[17px] font-bold">Layk yig‘magan</span><span className="block text-[15px] text-muted">Yuklangan {num(a.loaded_count)} ta ichida {num(a.zero_like_count)} tasi</span></span>
              <span aria-hidden className="text-2xl text-muted">›</span>
            </Link>
          </div>
          <Link to={`/a/${a.id}/comments`} className="key mt-5">Olingan kommentlar</Link>
          <div className="mt-3 flex flex-wrap justify-between gap-x-6">
            <button className="link" onClick={() => openLink(a.url)}>Postni ochish</button>
            <button className="link" onClick={() => setConfirm(true)}>Yangilash</button>
          </div>
          <p className="text-sm text-muted">Yuklangan vaqti: {date(a.finished_at!)}</p>
          <FiltersSheet analysis={a} mode="random" open={sheet} onClose={() => setSheet(false)} />
        </>
      )}
      <Sheet open={confirm} onClose={() => setConfirm(false)} title="Postni yangilash" footer={
        <button className="key key-main w-full" disabled={refresh.busy} onClick={() => { setConfirm(false); void refresh.run(); }}>Yangilash</button>
      }>
        <p className="text-muted">Kommentlar qaytadan yig‘iladi va bugungi limitingizdan bitta tahlil ishlatiladi. Hozirgi natijalar tarixda qoladi.</p>
      </Sheet>
    </main>
  );
}

const Note = ({ children }: { children: React.ReactNode }) => (
  <p className="mt-4 rounded-2xl bg-saffron/15 px-4 py-3 text-[15px] font-medium text-saffron-ink">{children}</p>
);
