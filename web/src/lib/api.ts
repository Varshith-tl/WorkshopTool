/**
 * API client.
 *
 * Every backend response is `{ success, data, error }`. Unwrapping happens here,
 * exactly once — callers get `data` or an `ApiError` they can render.
 */

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Envelope<T> = {
  success: boolean;
  data: T | null;
  error: { code: string; message: string } | null;
};

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      // Dev-only staff identity. Google SSO replaces this — Technical PRD §4.1.
      ...(process.env.NEXT_PUBLIC_DEV_USER
        ? { "X-Dev-User": process.env.NEXT_PUBLIC_DEV_USER }
        : {}),
      ...init.headers,
    },
  });

  let body: Envelope<T>;
  try {
    body = (await response.json()) as Envelope<T>;
  } catch {
    throw new ApiError("network_error", "The server sent an unreadable response.", response.status);
  }

  if (!response.ok || !body.success) {
    throw new ApiError(
      body.error?.code ?? "error",
      body.error?.message ?? "Something went wrong.",
      response.status,
    );
  }
  return body.data as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, payload?: unknown) =>
    request<T>(path, { method: "POST", body: payload ? JSON.stringify(payload) : undefined }),
};

// --- Domain types. Replaced by src/lib/api/types.gen.ts once `npm run gen:api`
// --- runs against a live API. Kept minimal and hand-written until then.

export type Workspace = {
  id: string;
  name: string;
  slug: string;
  status: string;
  created_at: string;
};

export type Workshop = {
  id: string;
  workspace_id: string;
  title: string;
  join_code: string;
  status: "draft" | "live" | "closed";
  scheduled_at: string | null;
  duration_minutes: number | null;
  created_at: string;
};

export type WorkshopVersion = {
  id: string;
  workshop_id: string;
  ordinal: number;
  kind: "primary" | "executive";
  enabled_at: string | null;
  created_at: string;
};

export type Participant = {
  id: string;
  workshop_id: string;
  name: string;
  email: string;
  joined_at: string;
};

export const PAIN_POINT_CATEGORIES = [
  { value: "pain_point", label: "Business pain point" },
  { value: "manual_process", label: "Manual process" },
  { value: "repetitive_work", label: "Repetitive work" },
  { value: "department_challenge", label: "Department challenge" },
  { value: "ai_opportunity", label: "AI opportunity" },
] as const;

export type PainPointCategory = (typeof PAIN_POINT_CATEGORIES)[number]["value"];

export type PainPoint = {
  id: string;
  text: string;
  category: PainPointCategory;
  source: "pre_gate" | "floating";
  created_at: string;
};
