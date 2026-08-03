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
  put: <T>(path: string, payload?: unknown) =>
    request<T>(path, { method: "PUT", body: payload ? JSON.stringify(payload) : undefined }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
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
  origin: "new" | "connected";
  source_workshop_ids: string[];
  scheduled_at: string | null;
  duration_minutes: number | null;
  /** Derived from scheduled_at + duration_minutes. Never sent by the client. */
  scheduled_ends_at: string | null;
  admission: Admission;
  /** Why the room is shut, or null when it is open. Never re-derived here. */
  closed_reason: ClosedReason | null;
  /** Which version the room is on. `enabled_at` marks every version ever published. */
  live_version_id: string | null;
  /** Stage two — the grouped pain points and their economics, once it exists. */
  analysis_version_id: string | null;
  /** Whether the room may follow the organizer into stage two. */
  stage_gate: StageGate;
  /** The server's answer, not ours to compute — status, slot and override in one. */
  open_to_attendees: boolean;
  created_at: string;
};

/** Who decides whether attendees get in: the schedule, or the organizer. */
export type Admission = "scheduled" | "enabled" | "disabled";

/** Why the room is shut. Null when it is open. Decided by the server. */
export type ClosedReason =
  | "not_launched"
  | "disabled_by_organizer"
  | "before_the_window"
  | "after_the_window";

/** Whether the room may move from the presentation to the analysis. */
export type StageGate = "locked" | "allowed";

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
  /** Which theme took it, once the room has been grouped. */
  opportunity_id: string | null;
  created_at: string;
};

// --- live session -----------------------------------------------------------

export type Poll = {
  id: string;
  question: string;
  status: "draft" | "open" | "revealed";
  created_at: string;
  options: { id: string; label: string; votes?: number }[];
};

export type Question = {
  id: string;
  text: string;
  status: "open" | "answered" | "dismissed";
  created_at: string;
};

export type WorkshopEvent = { seq: number; kind: string; payload: Record<string, unknown> };

// --- Google AI Lab ----------------------------------------------------------

export const LAB_SURFACES = [
  { value: "gemini", label: "Gemini", host: "https://gemini.google.com/app" },
  { value: "ai_studio", label: "AI Studio", host: "https://aistudio.google.com/" },
  { value: "notebooklm", label: "NotebookLM", host: "https://notebooklm.google.com/" },
] as const;

export type Exercise = {
  id: string;
  title: string;
  instructions: string;
  surface: string;
  deep_link: string;
  suggested_prompt: string | null;
  is_active: boolean;
};

export type ExerciseProgress = {
  exercise_id: string;
  title: string;
  is_active: boolean;
  completed: number;
  participants: number;
};

export type Reflection = {
  id: string;
  exercise_id: string;
  what_i_tried: string;
  what_i_noticed: string;
  where_it_applies: string | null;
};

// --- prioritization ---------------------------------------------------------

export const DIMENSIONS = [
  { value: "business_value", label: "Business value" },
  { value: "strategic_alignment", label: "Strategic alignment" },
  { value: "technical_feasibility", label: "Technical feasibility" },
  { value: "organizational_readiness", label: "Organizational readiness" },
  { value: "risk", label: "Risk" },
  { value: "expected_impact", label: "Expected impact" },
] as const;

export type Dimension = (typeof DIMENSIONS)[number]["value"];

export type Assumptions = {
  people_affected: number;
  hours_each_per_week: number;
  hourly_cost: number;
  automation_potential: number;
  build_cost: number;
  run_cost_ratio: number;
};

export type Economics = {
  cost_today: number;
  cost_after: number;
  annual_saving: number;
  build_cost: number;
  run_cost_per_year: number;
  year_one_profit: number;
  ongoing_annual_profit: number;
  /** null when it never pays back — a real answer, not a missing one. */
  payback_months: number | null;
  basis: string;
  source: "ai" | "facilitator";
  assumptions: Assumptions;
};

/** One of the raw things a person said, kept so a grouping can be disputed. */
export type MemberSubmission = {
  id: string;
  text: string;
  category: PainPointCategory;
  created_at: string;
};

export type Opportunity = {
  id: string;
  title: string;
  summary: string | null;
  score: number | null;
  score_source: "ai" | "participant" | "facilitator" | null;
  participant_count: number;
  /** Distinct people who raised it — what the economics multiply by. */
  voices: number;
  contribution_count: number;
  economics: Economics | null;
  /** What to do first: importance tempered by whether it could be built. */
  priority_score: number | null;
  /** How much it matters: how much of the room raised it, and what it costs. */
  importance_score: number | null;
  /** The paragraph a facilitator says standing next to the bar. */
  explainer: string | null;
  /** Detail route only — the list does not carry them. */
  member_submissions?: MemberSubmission[];
};

// --- foundations ------------------------------------------------------------

export type Invitation = {
  id: string;
  email: string;
  role: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  token?: string;
};

export type WorkshopDocument = {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  extraction_status: string;
  extracted_text: string | null;
};

export type ResearchField = {
  path: string;
  value: string;
  source: "ai" | "human";
  edited_at: string | null;
};

/** Multipart upload. Content-Type must be left to the browser for the boundary. */
export async function uploadDocument(workspaceId: string, file: File): Promise<WorkshopDocument> {
  const form = new FormData();
  form.append("file", file);
  const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  const response = await fetch(`${base}/api/v1/workspaces/${workspaceId}/documents`, {
    method: "POST",
    credentials: "include",
    headers: process.env.NEXT_PUBLIC_DEV_USER
      ? { "X-Dev-User": process.env.NEXT_PUBLIC_DEV_USER }
      : {},
    body: form,
  });
  const body = (await response.json()) as Envelope<WorkshopDocument>;
  if (!response.ok || !body.success) {
    throw new ApiError(body.error?.code ?? "error", body.error?.message ?? "Upload failed", response.status);
  }
  return body.data as WorkshopDocument;
}

/**
 * Subscribe to a workshop's events over SSE.
 *
 * EventSource reconnects on its own and replays `Last-Event-ID`, so a dropped
 * connection resumes at the exact cursor rather than re-delivering everything.
 * Returns an unsubscribe function.
 */
export function subscribeToEvents(
  streamPath: string,
  onEvent: (event: { seq: number; kind: string; payload: unknown }) => void,
): () => void {
  const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  // EventSource cannot set headers, so dev identity rides as a query param.
  const dev = process.env.NEXT_PUBLIC_DEV_USER
    ? `?dev_user=${encodeURIComponent(process.env.NEXT_PUBLIC_DEV_USER)}`
    : "";
  const source = new EventSource(`${base}${streamPath}${dev}`, { withCredentials: true });

  const handler = (event: MessageEvent) => {
    let payload: unknown = null;
    try {
      payload = JSON.parse(event.data);
    } catch {
      /* a frame we cannot parse is a frame we ignore */
    }
    onEvent({ seq: Number(event.lastEventId), kind: event.type, payload });
  };

  // Every kind the API publishes arrives as its own SSE event type.
  for (const kind of [
    "pain_point.created",
    "poll.launched",
    "poll.revealed",
    "poll.voted",
    "question.asked",
    "exercise.activated",
    "exercise.completed",
    "opportunity.scored",
    "exercise.updated",
    "question.answered",
    "stage.gate",
    "edit.requested",
  ]) {
    source.addEventListener(kind, handler as EventListener);
  }

  return () => source.close();
}

// --- editing and jobs -------------------------------------------------------

export type EditTurn = {
  id: string;
  version_id: string;
  resulting_version_id: string | null;
  job_id: string | null;
  instruction: string;
  created_at: string;
};

export type Job = {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed";
  attempts: number;
  result: Record<string, unknown> | null;
  error: string | null;
};

/** A short-lived capability URL for the content host. Re-fetch when it expires. */
export type ContentUrl = { url: string; expires_in: number };

// --- guided setup -----------------------------------------------------------

/** The readiness state the workshop screen drives off — one call, one answer. */
export type Setup = {
  step: "focus" | "research" | "experience" | "done";
  focus: string | null;
  sources: number;
  research_status: "not_started" | "running" | "succeeded" | "failed";
  research_error: string | null;
  has_experience: boolean;
  versions: number;
};

/** Upload material against one workshop, not the whole workspace. */
export async function uploadWorkshopSource(
  workspaceId: string,
  workshopId: string,
  file: File,
): Promise<WorkshopDocument> {
  const form = new FormData();
  form.append("file", file);
  const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  const response = await fetch(
    `${base}/api/v1/workspaces/${workspaceId}/workshops/${workshopId}/sources`,
    {
      method: "POST",
      credentials: "include",
      headers: process.env.NEXT_PUBLIC_DEV_USER
        ? { "X-Dev-User": process.env.NEXT_PUBLIC_DEV_USER }
        : {},
      body: form,
    },
  );
  const body = (await response.json()) as Envelope<WorkshopDocument>;
  if (!response.ok || !body.success) {
    throw new ApiError(
      body.error?.code ?? "error",
      body.error?.message ?? "Upload failed",
      response.status,
    );
  }
  return body.data as WorkshopDocument;
}
