const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];
export const num = (n: number) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
/** 47211 -> 47.2K; 10 000 gacha to'liq son. */
export function short(n: number) {
  if (n < 10_000) return num(n);
  const [value, unit] = n >= 999_950 ? [n / 1e6, "M"] : [n / 1e3, "K"];
  return value.toFixed(1).replace(/\.0$/, "") + unit;
}
export const people = (count: number) => `${num(count)} kishi`;
export const pickedFrom = (mode: string, count: number) => (mode === "top_likes" ? `Tanlovdagi ${people(count)} ichida` : `${people(count)} ichidan tanlandi`);
/** Postda 47.5K komment, tanlovda 1 000 kishi */
export const numbers = (d: { comments_count: number | null; people: number; participants: number }) =>
  capital(`${d.comments_count === null ? "" : `postda ${short(d.comments_count)} komment, `}tanlovda ${people(d.people)}${d.participants === d.people ? "" : `, qatnashdi ${num(d.participants)}`}`);
export const capital = (s: string) => s[0].toUpperCase() + s.slice(1);
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
export function date(iso: string, withTime = true) {
  const d = new Date(iso);
  const year = d.getFullYear() === new Date().getFullYear() ? "" : ` ${d.getFullYear()}`;
  const time = withTime ? `, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}` : "";
  return `${d.getDate()}-${MONTHS[d.getMonth()]}${year}${time}`;
}
export const profile = (username: string) => `https://www.instagram.com/${encodeURIComponent(username)}/`;
export const MODE = { random: "Random g‘olib", top_likes: "Eng ko‘p layk", zero_likes: "Layk yig‘magan" } as const;
