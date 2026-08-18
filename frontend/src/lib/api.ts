import type {
  AISettings,
  Article,
  ArticleDetail,
  Brand,
  CalendarData,
  Dashboard,
  Idea,
  JobRun,
  PublishingChannel,
  ChannelCatalogueItem,
  CustomSourceIn,
  ScheduledJob,
  SetupStatus,
  Source,
  BlockedSource,
  SourceCatalogueItem,
  SourceTestResult,
  Suggestions,
  Topic,
  TopicDetail,
} from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "";

/** 帶著狀態碼的 API 錯誤，讓 UI 能分辨「後端掛了」與「這支 API 有問題」。 */
export class ApiError extends Error {
  status: number;
  /** 後端根本沒回應（連線被拒或 proxy 接不到），不是 API 本身的錯誤 */
  offline: boolean;

  constructor(message: string, status: number, offline: boolean) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.offline = offline;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...init,
    });
  } catch (e) {
    // 沒有 proxy 時（直連後端）後端掛掉，fetch 直接丟 TypeError
    throw new ApiError(e instanceof Error ? e.message : String(e), 0, true);
  }

  if (!res.ok) {
    // FastAPI 的錯誤在 detail 欄位；解析失敗就退回狀態碼，別讓 UI 拿到空訊息
    let message = `${res.status} ${res.statusText}`;
    let isJson = false;
    try {
      const body = await res.json();
      isJson = true;
      if (body?.detail) message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* 回應不是 JSON，沿用狀態碼訊息 */
    }
    // 走 vite proxy 時後端掛掉會變成 proxy 自己回的 5xx，而且不是 JSON。
    // FastAPI 的錯誤一律是 JSON，所以「5xx + 非 JSON」幾乎必定是後端沒起來。
    const offline = res.status >= 500 && !isJson;
    throw new ApiError(message, res.status, offline);
  }

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });

const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PATCH", body: JSON.stringify(body) });

const put = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PUT", body: JSON.stringify(body) });

export const api = {
  dashboard: () => request<Dashboard>("/api/dashboard"),
  health: () => request<{ status: string; ai_provider: string }>("/api/health"),

  topics: (params?: {
    sort?: string;
    min_score?: number;
    category?: string;
    limit?: number;
    newsworthy?: boolean;
  }) => {
    const q = new URLSearchParams();
    if (params?.sort) q.set("sort", params.sort);
    if (params?.min_score) q.set("min_score", String(params.min_score));
    if (params?.category) q.set("category", params.category);
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.newsworthy !== undefined) q.set("newsworthy", String(params.newsworthy));
    return request<Topic[]>(`/api/topics?${q}`);
  },
  topic: (id: number) => request<TopicDetail>(`/api/topics/${id}`),
  refreshTopics: () => post<{ new_items: number; topics_updated: number }>("/api/topics/refresh"),
  rescoreTopic: (id: number) => post<Topic>(`/api/topics/${id}/rescore`),

  articles: (status?: string) =>
    request<Article[]>(`/api/articles${status ? `?status=${status}` : ""}`),
  article: (id: number) => request<ArticleDetail>(`/api/articles/${id}`),
  articleStatuses: () => request<string[]>("/api/articles/statuses"),
  updateArticle: (id: number, body: Partial<ArticleDetail>) =>
    patch<ArticleDetail>(`/api/articles/${id}`, body),
  deleteArticle: (id: number) => request<{ ok: boolean }>(`/api/articles/${id}`, { method: "DELETE" }),
  generateArticle: (body: {
    idea_id?: number;
    topic_id?: number;
    language?: string;
    audience?: string | null;
  }) => post<ArticleDetail>("/api/articles/generate", { language: "zh-TW", ...body }),
  publish: (id: number, channel: string, schedule_at?: string | null) =>
    post<{ ok: boolean; message: string }>(`/api/articles/${id}/publish`, { channel, schedule_at }),
  approveChannel: (id: number, channel: string) =>
    post<{ ok: boolean; status: string }>(`/api/articles/${id}/channels/${channel}/approve`),

  jobs: () => request<ScheduledJob[]>("/api/jobs"),
  createJob: (body: Partial<ScheduledJob>) => post<ScheduledJob>("/api/jobs", body),
  updateJob: (id: number, body: Partial<ScheduledJob>) => put<ScheduledJob>(`/api/jobs/${id}`, body),
  deleteJob: (id: number) => request<{ ok: boolean }>(`/api/jobs/${id}`, { method: "DELETE" }),
  runJob: (id: number) => post<{ ok: boolean; message: string }>(`/api/jobs/${id}/run`),
  runMonitor: () => post<{ ok: boolean; message: string }>("/api/jobs/run/monitor"),
  runArticleJob: () => post<{ ok: boolean; message: string }>("/api/jobs/run/article"),
  runs: () => request<JobRun[]>("/api/jobs/runs"),
  run: (id: number) => request<JobRun>(`/api/jobs/runs/${id}`),

  sources: () => request<Source[]>("/api/sources"),
  updateSource: (id: number, enabled: boolean) =>
    patch<Source>(`/api/sources/${id}`, { enabled }),

  channels: () => request<PublishingChannel[]>("/api/channels"),
  updateChannel: (channel: string, body: Partial<PublishingChannel>) =>
    patch<PublishingChannel>(`/api/channels/${channel}`, body),

  brand: () => request<Brand>("/api/brand"),
  updateBrand: (body: Partial<Brand>) => put<Brand>("/api/brand", body),

  ideas: (params?: { source?: string; status?: string; pillar?: string; audience?: string }) => {
    const q = new URLSearchParams();
    Object.entries(params ?? {}).forEach(([k, v]) => v && q.set(k, v));
    return request<Idea[]>(`/api/ideas?${q}`);
  },
  createIdea: (body: Partial<Idea>) => post<Idea>("/api/ideas", body),
  updateIdea: (id: number, body: Partial<Idea>) => patch<Idea>(`/api/ideas/${id}`, body),
  deleteIdea: (id: number) => request<{ ok: boolean }>(`/api/ideas/${id}`, { method: "DELETE" }),
  refreshNewsIdeas: () => post<Idea[]>("/api/ideas/refresh-news"),
  autoSchedule: (weeks = 4) => post<Idea[]>(`/api/ideas/auto-schedule?weeks=${weeks}`),

  calendar: () => request<CalendarData>("/api/calendar"),

  setupStatus: () => request<SetupStatus>("/api/setup/status"),
  suggestions: () => request<Suggestions>("/api/setup/suggestions"),
  sourceCatalogue: () =>
    request<{ catalogue: SourceCatalogueItem[]; blocked: Record<string, BlockedSource> }>(
      "/api/setup/sources/catalogue",
    ),
  addSources: (names: string[]) => post<Source[]>("/api/setup/sources", { names }),
  channelCatalogue: () => request<ChannelCatalogueItem[]>("/api/setup/channels/catalogue"),
  addChannels: (names: string[]) => post<PublishingChannel[]>("/api/setup/channels", { names }),
  addJobs: (names: string[]) => post<ScheduledJob[]>("/api/setup/jobs", { names }),
  removeSource: (id: number) =>
    request<void>(`/api/setup/sources/${id}`, { method: "DELETE" }),
  removeChannel: (channel: string) =>
    request<void>(`/api/setup/channels/${channel}`, { method: "DELETE" }),
  testSource: (body: CustomSourceIn) => post<SourceTestResult>("/api/setup/sources/test", body),
  addCustomSource: (body: CustomSourceIn) => post<Source>("/api/setup/sources/custom", body),

  articleHtml: async (id: number) => {
    const res = await fetch(`${BASE}/api/articles/${id}/html`);
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.text();
  },
  articleHtmlFragment: async (id: number) => {
    const res = await fetch(`${BASE}/api/articles/${id}/html/fragment`);
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.text();
  },

  aiSettings: () => request<AISettings>("/api/settings/ai"),
  updateAISettings: (body: AISettings) => put<AISettings>("/api/settings/ai", body),
};
