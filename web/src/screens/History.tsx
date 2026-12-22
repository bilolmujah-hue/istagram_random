import { useState } from "react";
import { Link } from "react-router-dom";
import { Avatar, Empty, ErrorView, Skeletons } from "../components/ui";
import type { Analysis, DrawBrief } from "../lib/api";
import { date, MODE } from "../lib/format";
import { usePaged } from "../lib/hooks";
import { useDrum } from "../lib/stage";
import { haptic } from "../lib/tg";
import { AnalysisLine } from "./Home";

const SIZE = 20;

function List<T>({ path, empty, row }: { path: string; empty: [string, string]; row: (item: T) => React.ReactNode }) {
  const list = usePaged<T>((offset) => `${path}?limit=${SIZE}&offset=${offset}`, path, (r) => r as T[], SIZE);
  if (!list.items) return list.error ? <ErrorView compact error={list.error} onRetry={list.load} /> : <Skeletons count={6} />;
  if (!list.items.length) return <Empty title={empty[0]} text={empty[1]}><Link className="key" to="/">Havola qo‘yish</Link></Empty>;
  return (
    <>
      <div className="rows rows-grid">{list.items.map(row)}</div>
      {list.error ? <button className="key my-4 w-full" onClick={list.load}>Davomini yuklash</button> : !list.end && <div ref={list.sentinel}><Skeletons count={2} /></div>}
    </>
  );
}

export function History() {
  useDrum("idle", 0.1, 0.2, { visible: false });
  const [tab, setTab] = useState<"draws" | "analyses">("draws");
  return (
    <main className="page page-list">
      <h1 className="text-2xl">Tarix</h1>
      <div className="mt-4 mb-2 grid grid-cols-2 wide:w-[420px] gap-1 rounded-2xl bg-surface p-1" role="group" aria-label="Tarix turi">
        {([["draws", "Tanlovlar"], ["analyses", "Tahlillar"]] as const).map(([value, label]) => (
          <button key={value} aria-pressed={tab === value} className={`min-h-11 rounded-xl font-semibold ${tab === value ? "bg-saffron text-night" : "text-muted"}`} onClick={() => { haptic.tick(); setTab(value); }}>{label}</button>
        ))}
      </div>
      {tab === "draws" ? (
        <List<DrawBrief> key="d" path="/draws" empty={["Tanlovlar yo‘q", "G‘olib tanlaganingizda natijasi shu yerda saqlanadi."]} row={(d) => (
          <Link key={d.id} to={`/d/${d.id}`} className="flex min-h-[76px] items-center gap-3.5 py-3">
            <Avatar src={d.avatar} name={d.winners[0]} />
            <span className="min-w-0 flex-1">
              <span className="block truncate font-semibold">@{d.winners[0]}{d.winners.length > 1 && ` va yana ${d.winners.length - 1} ta`}</span>
              <span className="block text-sm text-muted">{MODE[d.mode]}, {date(d.created_at)}</span>
            </span>
            {d.mode !== "top_likes" && <span className="shrink-0 text-sm font-semibold text-turquoise-ink">{d.attempt}-urinish</span>}
          </Link>
        )} />
      ) : (
        <List<Analysis> key="a" path="/analyses" empty={["Tahlillar yo‘q", "Instagram havolasini qo‘ysangiz, tahlil shu yerda ko‘rinadi."]} row={(a) => <AnalysisLine key={a.id} a={a} />} />
      )}
    </main>
  );
}
