import type { Comment } from "../lib/api";
import { date, num, profile } from "../lib/format";
import { openLink } from "../lib/tg";
import { Avatar } from "./ui";

export function CommentRow({ c, place }: { c: Comment; place?: number }) {
  return (
    <button className="flex w-full items-start gap-3 py-3.5 text-left" onClick={() => openLink(profile(c.username))} aria-label={`${c.username} profilini ochish`}>
      {place && <span className="font-display w-6 shrink-0 pt-3 text-center text-sm font-bold text-muted tabular-nums">{place}</span>}
      <Avatar src={c.avatar} name={c.username} />
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline justify-between gap-3">
          <span className="truncate font-semibold">{c.username}{c.is_verified && <span className="text-turquoise-ink" title="Tasdiqlangan"> ✓</span>}</span>
          <span className="shrink-0 text-sm font-semibold text-saffron-ink tabular-nums">♥ {num(c.likes)}</span>
        </span>
        <span className="clamp mt-0.5 break-words text-[15px]" style={{ WebkitLineClamp: 4 }}>{c.text || "Matnsiz komment"}</span>
        {c.posted_at && <span className="mt-1 block text-[13px] text-muted">{date(c.posted_at)}</span>}
      </span>
    </button>
  );
}
