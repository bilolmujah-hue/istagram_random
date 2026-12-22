import { tg } from "./tg";

export type AppErr = { code: string; title: string; message: string; action: string };
export type Analysis = {
  id: string; url: string; shortcode: string; status: "queued" | "collecting" | "sorting" | "done" | "failed";
  created_at: string; elapsed_seconds: number; collected: number; loaded_count: number; unique_authors: number;
  zero_like_count: number; likes_count: number | null; comments_count: number | null; max_comments: number;
  is_truncated: boolean; is_partial: boolean; is_newest: boolean; is_expired: boolean; owner_username: string | null;
  finished_at: string | null; error: AppErr | null;
};
export type Comment = {
  comment_id: string; username: string; text: string; likes: number; posted_at: string | null; avatar: string | null; is_verified: boolean;
};
export type Filters = {
  winners: number; reserves: number; unique_people: boolean; exclude_owner: boolean; owner_username: string; keywords: string[];
  min_mentions: number; min_likes: number; max_likes?: number | null; exclude_usernames: string[];
};
export type Mode = "random" | "top_likes" | "zero_likes";
export type Draw = {
  id: string; analysis_id: string | null; mode: Mode; attempt: number; total_attempts: number; excluded_previous: boolean;
  filters: Partial<Filters>; participants: number; eligible_comments: number; loaded_count: number; comments_count: number | null;
  winners: Comment[]; reserves: Comment[]; is_newest: boolean; is_tie: boolean; post_url: string; created_at: string; public_url: string; reel: string[];
};
export type DrawBrief = {
  id: string; mode: Mode; attempt: number; post_url: string; winners: string[]; avatar: string | null; participants: number; created_at: string;
};
export type Me = { id: number; first_name: string; is_admin: boolean; used_today: number; daily_limit: number; max_comments: number };
export type Limits = { max_comments: number; daily_limit_per_user: number; daily_limit_global: number };
export type AdminUser = {
  id: number; username: string | null; first_name: string; is_blocked: boolean; daily_limit: number | null; runs_total: number;
  runs_today: number; last_seen_at: string;
};
export type Admin = {
  users_total: number; users_today: number; runs_today: number; failed_today: number; comments_today: number; draws_today: number;
  cost_today: number; cost_month: number; limits: Limits; errors: { code: string; title: string; detail: string; url: string; created_at: string }[];
};

export class ApiError extends Error {
  constructor(public info: AppErr) { super(info.message); }
}
const OFFLINE: AppErr = {
  code: "offline", title: "Internet yo‘q", message: "Ulanishni tekshirib, qayta urinib ko‘ring.", action: "retry",
};
const BROKEN: AppErr = {
  code: "internal", title: "Server javob bermadi", message: "Bir necha soniyadan keyin qayta urinib ko‘ring.", action: "retry",
};
export const errorOf = (e: unknown): AppErr => (e instanceof ApiError ? e.info : BROKEN);

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: {
        Authorization: `tma ${tg()?.initData ?? ""}`,
        ...(body !== undefined && { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(30_000),
    });
  } catch {
    throw new ApiError(OFFLINE);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(data?.code ? data : BROKEN);
  return data as T;
}
