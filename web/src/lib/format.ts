const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];
export const num = (n: number) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
export function date(iso: string, withTime = true) {
  const d = new Date(iso);
  const year = d.getFullYear() === new Date().getFullYear() ? "" : ` ${d.getFullYear()}`;
  const time = withTime ? `, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}` : "";
  return `${d.getDate()}-${MONTHS[d.getMonth()]}${year}${time}`;
}
export const profile = (username: string) => `https://www.instagram.com/${encodeURIComponent(username)}/`;
export const MODE = { random: "Random g‘olib", top_likes: "Eng ko‘p layk", zero_likes: "Layk yig‘magan" } as const;
