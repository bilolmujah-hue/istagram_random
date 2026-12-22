import { useDrum } from "../lib/stage";
import { useGet } from "../lib/hooks";

export function Outside() {
  useDrum("idle", 0.32, 0.34);
  const { data } = useGet<{ username: string | null }>("/public/bot");
  return (
    <main className="page justify-end">
      <h1 className="text-3xl">Ilova Telegram ichida ochiladi</h1>
      <p className="mt-3 text-muted">Botga kiring va «Ochish» tugmasini bosing.</p>
      {data?.username && <a className="key key-main mt-7" href={`https://t.me/${data.username}`}>Botni ochish</a>}
    </main>
  );
}
