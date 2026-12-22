import confetti from "canvas-confetti";
import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { CommentRow } from "../components/CommentRow";
import { Reel } from "../components/Reel";
import { Avatar, ErrorView, Sheet, Skeletons, useToast } from "../components/ui";
import { api, errorOf, type Comment, type Draw } from "../lib/api";
import { date, num, pickedFrom, poolText, profile, short } from "../lib/format";
import { useGet } from "../lib/hooks";
import { isWide, reducedMotion, useDrum } from "../lib/stage";
import { copy, haptic, inTelegram, openLink, tg } from "../lib/tg";

function party() {
  haptic.success();
  if (reducedMotion()) return undefined;
  const base = { colors: ["#ffb726", "#26d0ce", "#f2f5ff", "#3d63f0"], disableForReducedMotion: true, zIndex: 30, ticks: 220 };
  void confetti({ ...base, particleCount: 90, spread: 80, startVelocity: 42, origin: { x: 0.5, y: 0.34 } });
  return window.setTimeout(() => {
    void confetti({ ...base, particleCount: 45, angle: 60, spread: 60, origin: { x: 0, y: 0.6 } });
    void confetti({ ...base, particleCount: 45, angle: 120, spread: 60, origin: { x: 1, y: 0.6 } });
  }, 220);
}

export function Result() {
  const id = useParams().id!;
  const location = useLocation();
  const go = useNavigate();
  const reel = (location.state as { reel?: string[] } | null)?.reel;
  const { data, error, reload } = useGet<Draw>(`/draws/${id}`);
  const [fresh, setFresh] = useState(false);
  if (error) return <main className="page"><ErrorView error={error} onRetry={reload} /></main>;
  if (!data || data.id !== id) return <main className="page"><div className="mt-[34svh] wide:mt-0"><Skeletons count={3} height={80} /></div></main>;
  if (reel) {
    return <Reel key={id} count={data.loaded_count} names={reel} winner={data.winners[0].username} onDone={() => { setFresh(true); go(".", { replace: true, state: null }); }} />;
  }
  return <Outcome key={id} draw={data} celebrate={fresh || data.mode === "top_likes"} />;
}

export function PublicResult() {
  const id = useParams().id!;
  const { data, error, reload } = useGet<Draw>(`/public/draws/${encodeURIComponent(id)}`);
  const bot = useGet<{ username: string | null }>("/public/bot");
  useDrum("idle", 0.17, 0.3, !data && !error);
  if (error) return (
    <main className="page">
      {error.code === "not_found"
        ? <div className="my-auto text-center"><h1 className="text-2xl">{error.title}</h1><p className="mt-3 text-muted">{error.message}</p></div>
        : <ErrorView error={error} onRetry={reload} />}
    </main>
  );
  if (!data) return <main className="page"><div className="mt-[34svh] wide:mt-0"><Skeletons count={3} height={80} /></div></main>;
  return <Outcome draw={data} isPublic bot={bot.data?.username ?? null} />;
}

function rules(d: Draw): [string, string][] {
  const f = d.filters;
  const list: [string, string][] = [];
  if (d.mode === "top_likes") list.push(["Qoida", "Eng ko‘p layk, teng bo‘lsa oldinroq yozgani"]);
  else {
    list.push(["Imkoniyat", f.unique_people ? "Har odamga bitta" : "Har kommentga bitta"]);
    if (d.mode === "zero_likes") list.push(["Kimlar", "Faqat layk olmagan kommentlar"]);
    if (f.exclude_owner) list.push(["Post egasi", `@${f.owner_username} qatnashmadi`]);
    if (f.keywords?.length) list.push(["Kalit so‘z", f.keywords.join(", ")]);
    if (f.min_mentions) list.push(["Belgilash", `Kamida ${f.min_mentions} ta @`]);
    if (f.min_likes) list.push(["Minimal layk", num(f.min_likes)]);
    if (f.exclude_usernames?.length) list.push(["Chiqarilganlar", f.exclude_usernames.map((u) => `@${u}`).join(", ")]);
    if (d.excluded_previous) list.push(["Takror", "Oldin chiqqanlar qatnashmadi"]);
  }
  list.push(["Ishtirokchilar", `${num(d.participants)} ta odam`], ["Shartga mos", `${num(d.eligible_comments)} ta komment`]);
  list.push(["Tanlovga olindi", poolText(d.loaded_count, d.is_newest)]);
  if (d.comments_count !== null) list.push(["Postda jami", `${short(d.comments_count)} komment`]);
  list.push(["Vaqti", date(d.created_at)], ["Tanlov ID", d.id]);
  return list;
}

function Hero({ c, label }: { c: Comment; label: string }) {
  return (
    <>
      <div className="flex justify-center" style={{ paddingTop: isWide(innerWidth, innerHeight) ? 0 : "max(20px, 5svh)" }}>
        <motion.div initial={{ scale: 0.2, y: -60 }} animate={{ scale: 1, y: 0 }} transition={{ type: "spring", damping: 11, stiffness: 150 }}
          className="rounded-full border-4 border-saffron bg-bg p-1.5 shadow-[0_0_70px_rgb(255_183_38/.4)]">
          <Avatar src={c.avatar} name={c.username} size={148} />
        </motion.div>
      </div>
      <p className="mt-5 text-center font-semibold text-muted">{label}</p>
      <h1 className="mt-1 text-center text-[clamp(20px,6.800vw,34px)] break-all text-saffron-ink" data-testid="winner">@{c.username}</h1>
      <blockquote className="mt-4 rounded-[24px] rounded-bl-md bg-surface px-5 py-4">
        <p className="clamp text-[17px] break-words" style={{ WebkitLineClamp: 8 }}>{c.text || "Matnsiz komment"}</p>
        <footer className="mt-2.5 flex flex-wrap gap-x-5 text-sm text-muted"><span className="font-semibold text-saffron-ink">♥ {num(c.likes)} ta layk</span>{c.posted_at && <span>{date(c.posted_at)}</span>}</footer>
      </blockquote>
    </>
  );
}

function Outcome({ draw: d, celebrate, isPublic, bot }: { draw: Draw; celebrate?: boolean; isPublic?: boolean; bot?: string | null }) {
  useDrum("idle", 0.2, 0.34, isWide(innerWidth, innerHeight), d.loaded_count);
  const go = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState<"again" | "share" | null>(null);
  const [exhausted, setExhausted] = useState<string | null>(null);
  const [shared, setShared] = useState(false);
  const top = useGet<{ items: Comment[] }>(d.mode === "top_likes" && d.analysis_id ? `/analyses/${d.analysis_id}/top` : null);
  useEffect(() => {
    if (!celebrate) return;
    const timer = party();
    return () => { clearTimeout(timer); confetti.reset(); };
  }, []);

  async function again(exclude: boolean) {
    setBusy("again");
    haptic.heavy();
    try {
      const next = await api<Draw>(`/analyses/${d.analysis_id}/draws`, "POST", { mode: d.mode, filters: d.filters, again: exclude });
      go(`/d/${next.id}`, { replace: true, state: { reel: next.reel } });
    } catch (e) {
      const info = errorOf(e);
      if (info.code === "all_drawn" || info.code === "too_many_winners") setExhausted(info.message);
      else toast(info.message, true);
      setBusy(null);
    }
  }
  async function share() {
    setBusy("share");
    haptic.tap();
    try {
      await api(`/draws/${d.id}/share`, "POST");
      haptic.success();
      setShared(true);
    } catch (e) {
      toast(errorOf(e).message, true);
    }
    setBusy(null);
  }
  const copyText = async (text: string, ok: string) => { haptic.tap(); toast((await copy(text)) ? ok : "Nusxalab bo‘lmadi", false); };
  const shareLink = () => {
    const url = `https://t.me/share/url?url=${encodeURIComponent(d.public_url)}`;
    if (inTelegram()) tg()!.openTelegramLink(url); else openLink(url);
  };

  const one = d.winners.length === 1;
  const w = d.winners[0];
  return (
    <main className="page page-split">
      <div>
      {one ? <Hero c={w} label={d.mode === "top_likes" ? "Eng ko‘p layk yig‘gan" : "G‘olib"} /> : (
        <>
          <h1 className="mt-6 pr-12 text-3xl wide:mt-0" data-testid="winner">{d.winners.length} ta g‘olib</h1>
          <div className="rows mt-3">
            {d.winners.map((c, i) => (
              <motion.div key={c.username} initial={{ opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: celebrate ? 0.1 + i * 0.12 : 0 }}><CommentRow c={c} place={i + 1} /></motion.div>
            ))}
          </div>
        </>
      )}
      <p className="mt-4 text-center font-semibold" data-testid="pool">{pickedFrom(d.mode, d.loaded_count, d.is_newest)}</p>
      {d.is_tie && <p className="mt-3 rounded-2xl bg-saffron/15 px-4 py-3 text-[15px] font-medium text-saffron-ink">Durang: ikkinchi o‘rinda ham {num(w.likes)} layk. Oldinroq yozgani birinchi bo‘ldi.</p>}
      {d.mode !== "top_likes" && (
        <p className="mt-4 text-center font-semibold"><span className="rounded-full bg-turquoise/15 px-4 py-2 text-turquoise-ink">{d.attempt}-urinish{d.total_attempts > 1 && `, jami ${d.total_attempts} ta`}</span></p>
      )}

      {!isPublic && (
        <>
          <div className="mt-6 grid gap-3.5">
            <button className="key key-main" disabled={busy !== null} onClick={share}>{busy === "share" ? "Rasm tayyorlanmoqda…" : "Natijani ulashish"}</button>
            {d.mode !== "top_likes" && <button className="key" disabled={busy !== null} onClick={() => again(true)}>🔄 {busy === "again" ? "Tanlanmoqda…" : "Yana yangi"}</button>}
          </div>
          <div className="mt-3 flex flex-wrap justify-between gap-x-6">
            {one && <button className="link" onClick={() => openLink(profile(w.username))}>Instagram profili</button>}
            {one ? <button className="link" onClick={() => copyText(`@${w.username}`, "Username nusxalandi")}>Username’ni nusxalash</button>
              : <button className="link" onClick={() => copyText(d.winners.map((x) => `@${x.username}`).join("\n"), "G‘oliblar ro‘yxati nusxalandi")}>Ro‘yxatni nusxalash</button>}
          </div>
        </>
      )}

      </div>
      <div>
      {d.reserves.length > 0 && <section className="mt-7 wide:first:mt-0"><h2 className="text-lg">Zaxira g‘oliblar</h2><div className="rows">{d.reserves.map((c, i) => <CommentRow key={c.username} c={c} place={i + 1} />)}</div></section>}
      {top.data && top.data.items.length > 1 && (
        <section className="mt-7 wide:first:mt-0"><h2 className="text-lg">Top {top.data.items.length}</h2><p className="text-sm text-muted">Yuklangan {poolText(d.loaded_count, d.is_newest)} ichida</p><div className="rows">{top.data.items.map((c, i) => <CommentRow key={c.comment_id} c={c} place={i + 1} />)}</div></section>
      )}

      <section className="mt-7 wide:first:mt-0">
        <h2 className="text-lg">{isPublic ? "Tasdiqlangan natija" : "Tanlov haqida"}</h2>
        {isPublic && <p className="mt-1.5 text-[15px] text-muted">Natija serverda saqlangan. Uni tashkilotchi ham o‘zgartira yoki o‘chira olmaydi.</p>}
        <dl className="rows mt-2">
          {rules(d).map(([k, v]) => <div key={k} className="flex justify-between gap-5 py-3 text-[15px]"><dt className="shrink-0 text-muted">{k}</dt><dd className="min-w-0 text-right font-medium break-words">{v}</dd></div>)}
        </dl>
      </section>
      <div className="mt-5 grid gap-3">
        <button className="key" onClick={() => openLink(d.post_url)}>Instagram postini ochish</button>
        {isPublic ? bot && <a className="key key-main" href={`https://t.me/${bot}`}>O‘zim ham tanlov o‘tkazaman</a> : (
          <>
            <button className="key" onClick={() => copyText(d.public_url, "Havola nusxalandi")}>Tasdiqlash havolasini nusxalash</button>
            <Link className="link justify-center" to="/">Boshqa video</Link>
          </>
        )}
      </div>

      </div>
      <Sheet open={shared} onClose={() => setShared(false)} title="Rasm yuborildi" footer={
        <div className="grid gap-3.5"><button className="key key-main" onClick={() => tg()?.close()}>Chatni ochish</button><button className="key" onClick={shareLink}>Havolani ulashish</button></div>
      }>
        <p className="text-muted">Natija rasmi botdagi chatingizda. Uni story’ga, guruhga yoki do‘stlaringizga yuborishingiz mumkin.</p>
      </Sheet>
      <Sheet open={exhausted !== null} onClose={() => setExhausted(null)} title="Yangi ishtirokchi qolmadi" footer={
        <button className="key key-main w-full" onClick={() => { setExhausted(null); void again(false); }}>Boshidan tanlash</button>
      }>
        <p className="text-muted">{exhausted} Boshidan tanlasangiz, oldin chiqqanlar ham yana qatnashadi. Bu ham alohida urinish bo‘lib yoziladi.</p>
      </Sheet>
    </main>
  );
}
