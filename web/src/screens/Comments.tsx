import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { CommentRow } from "../components/CommentRow";
import { FiltersSheet } from "../components/FiltersSheet";
import { Empty, ErrorView, Skeletons } from "../components/ui";
import type { Analysis, Comment } from "../lib/api";
import { num, people } from "../lib/format";
import { useGet, usePaged } from "../lib/hooks";
import { useDrum, useFlatBackground } from "../lib/stage";
import { haptic } from "../lib/tg";

const SIZE = 30;
const SORTS = [["likes", "Layk"], ["new", "Yangi"], ["old", "Eski"]] as const;

function CommentList({ id, query, empty, onTotal }: { id: string; query: string; empty: [string, string]; onTotal?: (n: number) => void }) {
  const list = usePaged<Comment>(
    (offset) => `/analyses/${id}/comments?${query}&limit=${SIZE}&offset=${offset}`, `${id}|${query}`,
    (r) => { const page = r as { items: Comment[]; total: number }; onTotal?.(page.total); return page.items; }, SIZE,
  );
  if (!list.items) return list.error ? <ErrorView compact error={list.error} onRetry={list.load} /> : <Skeletons count={7} height={76} />;
  if (!list.items.length) return <Empty title={empty[0]} text={empty[1]} />;
  return (
    <>
      <div className="rows rows-grid">{list.items.map((c) => <CommentRow key={c.comment_id} c={c} />)}</div>
      {list.error ? <button className="key my-4 w-full" onClick={list.load}>Davomini yuklash</button>
        : !list.end && <div ref={list.sentinel}><Skeletons count={2} height={76} /></div>}
    </>
  );
}

export function Comments() {
  useFlatBackground();
  useDrum("idle", 0.1, 0.2, { visible: false });
  const id = useParams().id!;
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<(typeof SORTS)[number][0]>("likes");
  const [total, setTotal] = useState<number | null>(null);
  useEffect(() => {
    const timer = setTimeout(() => setQ(text.trim()), 300);
    return () => clearTimeout(timer);
  }, [text]);
  return (
    <main className="page page-list">
      <h1 className="text-2xl">Kommentlar</h1>
      <div aria-hidden className="fixed inset-x-0 top-0 z-10 h-(--safe-top) bg-bg" />
      <p aria-live="polite" className="mt-1 text-muted">{total === null ? "Yuklanmoqda" : q ? `${num(total)} ta topildi` : `${people(total)}, har biridan bitta komment`}</p>
      <div className="sticky top-(--safe-top) z-10 -mx-5 bg-bg px-5 py-3 wide:grid wide:grid-cols-[1fr_340px] wide:items-center wide:gap-5">
        <input type="search" className="field" aria-label="Komment yoki username qidirish" placeholder="Komment yoki username" value={text} maxLength={100} onChange={(e) => setText(e.target.value)} />
        <div className="mt-3 grid grid-cols-3 wide:mt-0 gap-1 rounded-2xl bg-surface p-1" role="group" aria-label="Saralash">
          {SORTS.map(([value, label]) => (
            <button key={value} aria-pressed={sort === value} className={`min-h-11 rounded-xl font-semibold ${sort === value ? "bg-saffron text-night" : "text-muted"}`}
              onClick={() => { haptic.tick(); setSort(value); }}>{label}</button>
          ))}
        </div>
      </div>
      <CommentList id={id} query={`sort=${sort}&q=${encodeURIComponent(q)}`} onTotal={setTotal} empty={["Hech narsa topilmadi", "Boshqa so‘z yoki username bilan qidiring."]} />
    </main>
  );
}

export function ZeroLikes() {
  useDrum("idle", 0.1, 0.2, { visible: false });
  const id = useParams().id!;
  const { data, error, reload } = useGet<Analysis>(`/analyses/${id}`);
  const [sheet, setSheet] = useState(false);
  if (error) return <main className="page"><ErrorView error={error} onRetry={reload} /></main>;
  if (!data) return <main className="page page-list"><Skeletons count={6} /></main>;
  return (
    <main className="page page-list">
      <h1 className="text-[clamp(26px,7.800vw,36px)]">{people(data.zero_like_count)} layk olmagan</h1>
      <p className="mt-2 text-muted">Tanlovdagi {people(data.unique_authors)} ichida. G‘olibni faqat shu layksizlardan tanlash mumkin.</p>
      {data.zero_like_count > 0 && !data.is_expired && <button className="key key-main mt-5 w-full wide:w-[360px]" onClick={() => { haptic.tap(); setSheet(true); }}>🎲 Shulardan random tanlash</button>}
      <div className="mt-5"><CommentList id={id} query="zero=true&sort=new" empty={["Hammaga layk bosilgan", "Tanlovdagi kommentlar ichida layksizi yo‘q."]} /></div>
      <FiltersSheet analysis={data} mode="zero_likes" open={sheet} onClose={() => setSheet(false)} />
    </main>
  );
}
