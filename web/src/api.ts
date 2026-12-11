// Typed client for the RabbitMQ Lab API.

export type Capability = "traces" | "metrics" | "logs";

export interface BackendLink { id: string; label: string; url: string; description?: string }
export interface Backend {
  id: string;
  title: string;
  description: string;
  vendor: string;
  capabilities: Capability[];
  query_languages: string[];
  components: { id: string; title: string; role: string }[];
  enabled: boolean;
  links: BackendLink[];
  link_templates: Record<string, string>;
  color?: string;
  settings: Record<string, string>;
  path?: string;
}

export interface ScenarioService { id: string; title: string; description: string; calls: string[]; role: string; online?: boolean; stats?: ServiceStats | null; changed?: { by: string; at: number; expires: number | null } }
export interface ServiceStats {
  role?: string; rate_per_s?: number; counts?: Record<string, number>; chaos?: Record<string, unknown>; blocked?: boolean; last_error?: string | null; active?: boolean;
  nodes?: { node: string; container: string; detached: boolean }[]; faults?: Record<string, unknown>;
}
export interface Scenario { id: string; title: string; description: string; services: ScenarioService[]; runner_env: string[] }

export interface Meta {
  version: string;
  backends: Backend[];
  scenario: Scenario | null;
  runs_enabled: boolean;
  runner: "local" | "remote";
  nodes: string[];
  management_url: string;
  grafana_url: string;
  controller: boolean;
  plugin_errors: string[];
  capabilities: Capability[];
  intellisense?: boolean;
}

export interface ComponentHealth { ok: boolean; detail: string; mode?: string }
export interface Health {
  cluster: ComponentHealth & { nodes?: NodeInfo[] };
  runner: ComponentHealth;
  backends: Record<string, Record<string, ComponentHealth>>;
}

export type LessonKind = "code" | "config" | "query" | "quiz" | "task" | "read" | "experiment" | "incident";
export interface LessonOutline {
  id: string; slug: string; title: string; summary: string; kind: LessonKind; minutes: number;
  requires: string[]; concepts: string[]; assumes: string[];
}
export interface Module { id: string; title: string; description: string; assumes: string[]; lessons: LessonOutline[] }
export interface Pack {
  id: string; title: string; description: string; order: number; icon?: string;
  requires: { backends?: string[]; capabilities?: string[] };
  locked: boolean; missing: { backends: string[]; capabilities: string[] };
  modules: Module[];
}

export interface LessonFile { filename: string; language: string; content: string; support?: boolean }
export interface QuizQuestion { id: string; prompt: string; options?: { id: string; label: string }[]; multiple?: boolean; input?: "text"; kind?: "time" | "query"; language?: string; backend?: string; placeholder?: string }
export interface Lesson extends LessonOutline {
  module: string; pack: string; body: string;
  checks: { id: string; title: string; type: string }[];
  hints: string[];
  starter?: LessonFile; solution?: LessonFile; support: LessonFile[];
  query?: { backend: string; language: string; range_s?: number; examples?: { label: string; query: string }[] };
  quiz?: { questions: QuizQuestion[] };
  tools: string[];
  scenario?: { chaos?: Record<string, Record<string, unknown>>; load?: number; note?: string };
  runtime: { timeout?: number };
  workspace?: { type: "vhost" | "sandbox" | "cluster" } | null;
  console?: { nodes?: string[] | null; examples: string[]; lab: string[] } | null;
  env: Record<string, string>;
  experiment?: { hypothesis?: string; baseline_s?: number; duration_s?: number; recovery_s?: number; steady_state?: Record<string, unknown> } | null;
  incident?: { duration_s?: number; metrics_only?: boolean } | null;
}

export type CheckStatus = "pass" | "fail" | "pending";
export interface CheckResult { id: string; title: string; type: string; status: CheckStatus; detail: string }

export interface QueueInfo {
  name: string; durable: boolean; exclusive: boolean; auto_delete: boolean; type: string; arguments: Record<string, unknown>;
  policy: string | null; effective: Record<string, unknown>; node: string; state: string | null; storage_version?: number | null;
  messages: number; ready: number; unacked: number; persistent: number; consumers: number; memory?: number | null;
  mirrors: string[]; synced_mirrors: string[]; deleted?: boolean;
}
export interface ExchangeInfo { name: string; type: string; durable: boolean; auto_delete: boolean; internal: boolean; arguments: Record<string, unknown> }
export interface BindingInfo { source: string; destination: string; destination_type: string; routing_key: string; arguments: Record<string, unknown> }
export interface PolicyInfo { name: string; pattern: string; apply_to: string; definition: Record<string, unknown>; priority: number }
export interface VhostSnapshot {
  vhost: string; queues: QueueInfo[]; exchanges: ExchangeInfo[]; bindings: BindingInfo[]; policies: PolicyInfo[];
  consumers: { queue: string; tag: string; prefetch: number; ack_required: boolean; channel: string }[];
  connections: { name: string; node: string; channels: number; state: string; client: string | null }[];
  channels: { name: string; prefetch: number; unacked: number; unconfirmed: number; confirm: boolean; state: string }[];
  stats: Record<string, number>; time: number;
}
export interface DrainedMessage { body: string; routing_key: string; exchange: string; redelivered: boolean; properties: Record<string, unknown>; headers: Record<string, unknown>; death_reason: string | null; death_count: number; json: unknown }
export interface BrokerEvent { type: string; time: number; t: number; props: Record<string, unknown> }
export interface TraceRecord { kind: "publish" | "deliver"; target: string; user: string; exchange: string; routing_keys: string[]; routed_queues: string[]; redelivered: boolean; node: string; message_id: string | null; delivery_mode: number | null; body: string; t: number }
export interface LedgerEntry { id: string; key: string | null; seq: number | null; outcome: string; t: number; attempt: number }
export interface NodeInfo {
  name: string; running: boolean; mem_used?: number; mem_limit?: number; mem_alarm?: boolean; disk_free?: number; disk_free_limit?: number; disk_free_alarm?: boolean;
  fd_used?: number; fd_total?: number; partitions?: string[]; members?: string[]; running_nodes?: string[]; version?: string; container?: string;
}
export interface Peaks { connections: number; channels: number; consumers: number; queues: Record<string, { messages: number; ready: number; unacked: number; consumers: number }> }
export interface BrokerData {
  vhost: string; snapshot: VhostSnapshot | Record<string, never>; live?: VhostSnapshot | Record<string, never>; messages: Record<string, DrainedMessage[]>;
  events: BrokerEvent[]; peaks: Peaks; ledger: LedgerEntry[]; nodes: NodeInfo[]; trace: TraceRecord[]; user?: string;
}
export const EMPTY_BROKER: BrokerData = { vhost: "", snapshot: {}, messages: {}, events: [], peaks: { connections: 0, channels: 0, consumers: 0, queues: {} }, ledger: [], nodes: [], trace: [] };
export interface OutputLine { stream: "stdout" | "stderr" | "system"; text: string; t?: number }
export interface RunSummary {
  id: string; lesson: string; created: number; vhost: string;
  status: "queued" | "running" | "collecting" | "done" | "error";
  exit_code: number | null; duration_ms: number | null;
  counts: { queues: number; exchanges: number; bindings: number; messages: number; events: number; ledger: number };
  checks: CheckResult[];
}
export interface RunSnapshot extends RunSummary { output: OutputLine[]; broker: BrokerData }

export interface ConsoleEntry { line: string; node: string; code: number; output: string; t: number; duration_ms?: number }
export interface Workspace {
  type: "vhost" | "sandbox" | "cluster"; vhost: string; user: string; password: string; ready: boolean; error: string | null;
  sandbox: { id: string; nodes: { node: string; container: string; image: string }[] } | null;
  history: ConsoleEntry[]; events: { type: string; time: number; props: Record<string, unknown> }[];
  management_url?: string; live?: VhostSnapshot;
}

export interface QueryResult { columns: string[]; rows: unknown[][]; series: { name: string; labels: Record<string, string>; points: [number, number][] }[]; stats: Record<string, unknown>; error: string | null }

export interface PluginsInfo { backends: Backend[]; lesson_packs: { id: string; title: string; description: string; lessons: number; requires: Pack["requires"]; path: string }[]; scenarios: (Scenario & { path: string })[]; check_types: string[]; errors: string[] }

export interface User { id: string; username: string; display_name: string; role: "admin" | "learner" }
export interface Me { auth: "open" | "accounts"; user: User | null; signup: boolean; storage: string; scenario_control: "everyone" | "admins" }
export interface AdminUser extends User { created: number; last_seen: number | null; done: number; known: number; runs: number; last_lesson: string | null }

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { ...init, headers: { "content-type": "application/json", ...(init?.headers ?? {}) } });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not json */ }
    if (res.status === 401) window.dispatchEvent(new Event("sl:unauthorized"));
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body?: unknown) => request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

const lessonCache = new Map<string, Promise<Lesson>>();
const lessonsLoaded = new Map<string, Lesson>();

export const api = {
  me: () => request<Me>("/api/me"),
  login: (username: string, password: string) => post<{ user: User }>("/api/auth/login", { username, password }),
  signup: (username: string, password: string, display_name?: string) => post<{ user: User }>("/api/auth/signup", { username, password, display_name }),
  logout: () => post("/api/auth/logout"),
  adminUsers: () => request<AdminUser[]>("/api/admin/users"),
  adminCreate: (username: string, password: string, role: string) => post<User>("/api/admin/users", { username, password, role }),
  adminPatch: (id: string, body: { role?: string; password?: string }) => request(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  adminDelete: (id: string) => request(`/api/admin/users/${id}`, { method: "DELETE" }),
  meta: () => request<Meta>("/api/meta"),
  health: () => request<Health>("/api/health"),
  course: () => request<Pack[]>("/api/course"),
  /** Cached: lessons don't change while you browse, so revisiting or moving to a
   *  prefetched neighbour is instant. A failed load isn't cached. */
  lesson: (id: string): Promise<Lesson> => {
    let p = lessonCache.get(id);
    if (!p) {
      p = request<Lesson>(`/api/lessons/${id}`);
      lessonCache.set(id, p);
      p.then((l) => lessonsLoaded.set(id, l), () => undefined);
      p.catch(() => lessonCache.delete(id));
    }
    return p;
  },
  prefetchLesson: (id: string) => { void api.lesson(id).catch(() => undefined); },
  /** A lesson that has already loaded, available synchronously (no blank frame). */
  loadedLesson: (id: string): Lesson | undefined => lessonsLoaded.get(id),
  run: (lesson: string, code: string) => post<RunSummary>("/api/runs", { lesson, code }),
  query: (backend: string, language: string, query: string, lesson?: string, range_s?: number) =>
    post<{ result: QueryResult; checks: CheckResult[] }>("/api/query", { backend, language, query, lesson, range_s }),
  answer: (lesson: string, question: string, answer: string | string[]) => post<{ correct: boolean; explanation: string }>(`/api/lessons/${lesson}/answer`, { question, answer }),
  verify: (lesson: string) => post<{ checks: CheckResult[] }>(`/api/lessons/${lesson}/verify`),
  setup: (lesson: string) => post<{ applied: string[] }>(`/api/lessons/${lesson}/setup`),
  scenario: () => request<Scenario>("/api/scenario"),
  chaos: (service: string, body: Record<string, unknown>) => post(`/api/scenario/services/${service}/chaos`, body),
  load: (rps: number) => post("/api/scenario/load", { rps }),
  resetScenario: () => post("/api/scenario/reset"),
  workspace: (lesson: string, reset = false) => post<Workspace>(`/api/lessons/${lesson}/workspace${reset ? "?reset=true" : ""}`),
  workspaceState: (lesson: string) => request<Workspace>(`/api/lessons/${lesson}/workspace`),
  consoleRun: (lesson: string, line: string, node: string) => post<ConsoleEntry>(`/api/lessons/${lesson}/console`, { line, node }),
  check: (lesson: string) => post<{ checks: CheckResult[] }>(`/api/lessons/${lesson}/check`),
  cluster: () => request<{ nodes: NodeInfo[]; cluster_name: string; version: string; erlang: string; totals: Record<string, number>; object_totals: Record<string, number> }>("/api/cluster"),
  plugins: () => request<PluginsInfo>("/api/plugins"),
  suggest: (backend: string, language: string, kind = "metric") => request<string[]>(`/api/suggest/${backend}?language=${language}&kind=${kind}`),
};
