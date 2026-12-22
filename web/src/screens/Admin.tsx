import { useEffect, useState } from "react";
import { Empty, ErrorView, Sheet, Skeletons, Toggle, useToast } from "../components/ui";
import { api, errorOf, type Admin as Data, type AdminUser, type Limits } from "../lib/api";
import { date, num } from "../lib/format";
import { useGet, usePaged } from "../lib/hooks";
import { useDrum } from "../lib/stage";
import { haptic, openLink } from "../lib/tg";

const LIMITS: [keyof Limits, string][] = [
  ["daily_limit_per_user", "Bir odamga kuniga tahlil"], ["daily_limit_global", "Hammaga kuniga tahlil"], ["target_users", "Bitta tanlovga odam"], ["max_paid_comments", "Bitta tahlilga pullik komment"],
];
const digits = (s: string) => s.replace(/\D/g, "").slice(0, 7);

export function Admin() {
  useDrum("idle", 0.1, 0.2, { visible: false });
  const { data, error, reload } = useGet<Data>("/admin");
  if (error) return <main className="page"><ErrorView error={error} onRetry={reload} /></main>;
  if (!data) return <main className="page"><Skeletons count={6} height={80} /></main>;
  const stats: [string, string][] = [
    ["Bugungi tahlillar", num(data.runs_today)], ["Xato bilan tugagan", num(data.failed_today)], ["Yuklangan kommentlar", num(data.comments_today)],
    ["Bugungi tanlovlar", num(data.draws_today)], ["Bugun kirganlar", num(data.users_today)], ["Jami foydalanuvchilar", num(data.users_total)],
  ];
  return (
    <main className="page page-list">
      <header className="flex items-center justify-between"><h1 className="text-2xl">Admin</h1><button className="link" onClick={reload}>Yangilash</button></header>
      <div className="wide:grid wide:grid-cols-2 wide:gap-x-16">
      <div>
      <p className="font-display mt-5 text-4xl font-bold text-saffron-ink tabular-nums">${data.cost_today.toFixed(2)}</p>
      <p className="mt-1 text-muted">Bugungi taxminiy Apify xarajati. Oxirgi 30 kun: <b className="text-ink">${data.cost_month.toFixed(2)}</b></p>
      <dl className="rows mt-4">{stats.map(([k, v]) => <div key={k} className="flex justify-between py-3"><dt className="text-muted">{k}</dt><dd className="font-bold tabular-nums">{v}</dd></div>)}</dl>
      <LimitForm limits={data.limits} />
      </div>
      <div>
      <Users />
      <section className="mt-9">
        <h2 className="text-lg">Oxirgi xatolar</h2>
        {data.errors.length === 0 ? <p className="py-3 text-muted">Xato yo‘q.</p> : (
          <div className="rows">{data.errors.map((e, i) => (
            <button key={i} className="block w-full py-3 text-left" onClick={() => openLink(e.url)}>
              <span className="flex justify-between gap-3"><b>{e.title}</b><span className="shrink-0 text-sm text-muted">{date(e.created_at)}</span></span>
              {e.detail && <span className="clamp mt-1 text-sm break-words text-muted" style={{ WebkitLineClamp: 3 }}>{e.detail}</span>}
              <span className="block truncate text-sm text-turquoise-ink">{e.url}</span>
            </button>
          ))}</div>
        )}
      </section>
      </div>
      </div>
    </main>
  );
}

function LimitForm({ limits }: { limits: Limits }) {
  const [form, setForm] = useState(() => Object.fromEntries(Object.entries(limits).map(([k, v]) => [k, String(v)])) as Record<keyof Limits, string>);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  async function save() {
    setBusy(true);
    try {
      await api("/admin/limits", "PUT", Object.fromEntries(Object.entries(form).map(([k, v]) => [k, Number(v)])));
      haptic.success();
      toast("Limitlar saqlandi");
    } catch (e) { toast(errorOf(e).message, true); }
    setBusy(false);
  }
  const max = Number(form.max_paid_comments);
  return (
    <section className="mt-8">
      <h2 className="text-lg">Limitlar</h2>
      {LIMITS.map(([key, label]) => (
        <label key={key} className="flex min-h-[64px] items-center justify-between gap-4 font-medium">{label}
          <input className="field text-right" style={{ width: 110, minHeight: 46 }} inputMode="numeric" value={form[key]} onChange={(e) => setForm({ ...form, [key]: digits(e.target.value) })} />
        </label>
      ))}
      <p className="mb-3 text-sm text-muted">Bitta tahlil eng ko‘pi bilan taxminan ${(max * 0.00025 + 0.0014).toFixed(2)} turadi.</p>
      <button className="key w-full" disabled={busy || Object.values(form).some((v) => v === "")} onClick={save}>Limitlarni saqlash</button>
    </section>
  );
}

function Users() {
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [chosen, setChosen] = useState<AdminUser | null>(null);
  const [changed, setChanged] = useState<Record<number, AdminUser>>({});
  useEffect(() => { const t = setTimeout(() => setQ(text.trim()), 300); return () => clearTimeout(t); }, [text]);
  const list = usePaged<AdminUser>((o) => `/admin/users?q=${encodeURIComponent(q)}&limit=10&offset=${o}`, q, (r) => r as AdminUser[], 10);
  return (
    <section className="mt-9 wide:mt-5">
      <h2 className="text-lg">Foydalanuvchilar</h2>
      <input type="search" className="field mt-3" aria-label="Foydalanuvchi qidirish" placeholder="Ism, username yoki ID" value={text} maxLength={64} onChange={(e) => setText(e.target.value)} />
      {!list.items ? (list.error ? <ErrorView compact error={list.error} onRetry={list.load} /> : <Skeletons count={3} />)
        : list.items.length === 0 ? <Empty title="Topilmadi" text="Boshqa ism yoki ID yozib ko‘ring." />
        : <div className="rows">{list.items.map((u) => changed[u.id] ?? u).map((u) => (
          <button key={u.id} className="flex min-h-[68px] w-full items-center justify-between gap-3 text-left" onClick={() => setChosen(u)}>
            <span className="min-w-0"><span className="block truncate font-semibold">{u.first_name || u.id}{u.username && <span className="font-normal text-muted"> @{u.username}</span>}</span>
              <span className="block text-sm text-muted">Bugun {num(u.runs_today)}, jami {num(u.runs_total)} tahlil</span></span>
            {u.is_blocked && <span className="shrink-0 text-sm font-semibold text-danger">Bloklangan</span>}
          </button>
        ))}</div>}
      {list.items && list.items.length > 0 && !list.end && <button className="link" onClick={list.load}>Yana ko‘rsatish</button>}
      {chosen && <UserSheet key={chosen.id} user={chosen} onClose={() => setChosen(null)} onSaved={(u) => setChanged((c) => ({ ...c, [u.id]: u }))} />}
    </section>
  );
}

function UserSheet({ user, onClose, onSaved }: { user: AdminUser; onClose: () => void; onSaved: (u: AdminUser) => void }) {
  const [blocked, setBlocked] = useState(user.is_blocked);
  const [limit, setLimit] = useState(user.daily_limit === null ? "" : String(user.daily_limit));
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  async function save() {
    setBusy(true);
    try {
      onSaved(await api<AdminUser>(`/admin/users/${user.id}`, "PATCH", { is_blocked: blocked, daily_limit: limit === "" ? null : Number(limit) }));
      haptic.success();
      toast("Saqlandi");
      onClose();
    } catch (e) { toast(errorOf(e).message, true); setBusy(false); }
  }
  return (
    <Sheet open onClose={onClose} title={user.first_name || String(user.id)} footer={<button className="key key-main w-full" disabled={busy} onClick={save}>Saqlash</button>}>
      <p className="text-muted">ID {user.id}. Oxirgi kirgan: {date(user.last_seen_at)}</p>
      <div className="rows mt-2">
        <Toggle label="Bloklash" hint="Ilova va botdan foydalana olmaydi" value={blocked} onChange={setBlocked} />
        <label className="flex min-h-[72px] items-center justify-between gap-4 font-semibold"><span>Kunlik limit<span className="block text-sm font-normal text-muted">Bo‘sh bo‘lsa, umumiy limit</span></span>
          <input className="field text-right" style={{ width: 110, minHeight: 46 }} inputMode="numeric" placeholder="Umumiy" value={limit} onChange={(e) => setLimit(digits(e.target.value).slice(0, 4))} /></label>
      </div>
    </Sheet>
  );
}
