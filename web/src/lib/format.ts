const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];
export const num = (n: number) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
/** 47211 -> 47.2K; 10 000 gacha to'liq son. */
export function short(n: number) {
  if (n < 10_000) return num(n);
  const [value, unit] = n >= 999_950 ? [n / 1e6, "M"] : [n / 1e3, "K"];
  return value.toFixed(1).replace(/\.0$/, "") + unit;
}
export const poolText = (count: number, newest: boolean) => `${newest ? "eng yangi " : ""}${num(count)} ta komment`;
export function pickedFrom(mode: string, count: number, newest: boolean) {
  const text = poolText(count, newest);
  return mode === "top_likes" ? `Yuklangan ${text} ichida` : `${text[0].toUpperCase()}${text.slice(1)} ichidan tanlandi`;
}
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
export function date(iso: string, withTime = true) {
  const d = new Date(iso);
  const year = d.getFullYear() === new Date().getFullYear() ? "" : ` ${d.getFullYear()}`;
  const time = withTime ? `, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}` : "";
  return `${d.getDate()}-${MONTHS[d.getMonth()]}${year}${time}`;
}
export const profile = (username: string) => `https://www.instagram.com/${encodeURIComponent(username)}/`;
export const MODE = { random: "Random g‘olib", top_likes: "Eng ko‘p layk", zero_likes: "Layk yig‘magan" } as const;
