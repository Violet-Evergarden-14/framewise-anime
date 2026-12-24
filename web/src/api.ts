import type {
  BuildResponse,
  ChatState,
  CutDetailResponse,
  CutListResponse,
  CutSpec,
  CutState,
  FrameContext,
  GatesMeta,
  IssuesResponse,
  Job,
  MechanismResponse,
  Overview,
  ProjectSummary,
  ProviderInfo,
  ProviderTestResult,
  ProviderUpdate,
  ReviewPayload,
  ReviewRecord,
  SourceEntry,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  if (!res.ok) {
    let detail = res.statusText || `HTTP ${res.status}`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") detail = j.detail;
      else if (Array.isArray(j.detail)) {
        detail = j.detail.map((d: any) => (d && d.msg) || JSON.stringify(d)).join("; ");
      } else if (j.detail) detail = JSON.stringify(j.detail);
    } catch {
      /* ignore body parse errors */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

function jsonInit(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

const enc = encodeURIComponent;

export const api = {
  health: () => request<{ status: string; version: string }>("/health"),
  gatesMeta: () => request<GatesMeta>("/meta/gates"),
  projects: () => request<{ projects: ProjectSummary[] }>("/projects"),
  createProject: (body: Record<string, unknown>) =>
    request<ProjectSummary>("/projects", jsonInit("POST", body)),
  overview: (pid: string) => request<Overview>(`/projects/${enc(pid)}`),
  sources: (pid: string) =>
    request<{ sources: SourceEntry[]; preview: string }>(`/projects/${enc(pid)}/sources`),
  uploadSource: (pid: string, file: File, kind: string, notes: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (kind) fd.append("kind", kind);
    fd.append("notes", notes);
    return request<SourceEntry>(`/projects/${enc(pid)}/sources`, { method: "POST", body: fd });
  },
  doc: async <T = any>(pid: string, name: string): Promise<T | null> => {
    try {
      return await request<T>(`/projects/${enc(pid)}/docs/${enc(name)}`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  },
  design: (pid: string) =>
    request<{ registry: any; characters: any[]; art_bible: any; editable: boolean; edit_reason: string }>(
      `/projects/${enc(pid)}/design`,
    ),
  patchCharacter: (pid: string, characterId: string, patch: Record<string, unknown>) =>
    request<{ character_id: string; sheet: any; diff: any[]; resubmitted: boolean }>(
      `/projects/${enc(pid)}/design/characters/${enc(characterId)}`,
      jsonInit("PATCH", { patch }),
    ),
  patchArt: (pid: string, patch: Record<string, unknown>) =>
    request<{ art_bible: any; diff: any[]; resubmitted: boolean }>(
      `/projects/${enc(pid)}/design/art`,
      jsonInit("PATCH", { patch }),
    ),
  submitDesign: (pid: string) =>
    request<{ stage: string; gate: string }>(`/projects/${enc(pid)}/design/submit`, { method: "POST" }),
  chatGet: (pid: string) => request<ChatState>(`/projects/${enc(pid)}/chat`),
  chatPost: (pid: string, body: { message: string; provider?: string; context?: Record<string, unknown> }) =>
    request<ChatState>(`/projects/${enc(pid)}/chat`, jsonInit("POST", body)),
  chatApply: (pid: string, proposalId: string) =>
    request<{ chat: ChatState; result: any }>(
      `/projects/${enc(pid)}/chat/proposals/${enc(proposalId)}/apply`,
      { method: "POST" },
    ),
  chatDismiss: (pid: string, proposalId: string) =>
    request<{ chat: ChatState }>(`/projects/${enc(pid)}/chat/proposals/${enc(proposalId)}/dismiss`, {
      method: "POST",
    }),
  chatClear: (pid: string) => request<ChatState>(`/projects/${enc(pid)}/chat/clear`, { method: "POST" }),
  /* ---- model provider settings（「API 接入」） ---- */
  providers: () => request<{ providers: ProviderInfo[]; settings_file?: string }>("/providers"),
  saveProvider: (name: string, body: ProviderUpdate) =>
    request<{ provider: ProviderInfo; settings_file?: string }>(`/providers/${enc(name)}`, jsonInit("PUT", body)),
  clearProvider: (name: string) =>
    request<{ provider: ProviderInfo; settings_file?: string }>(`/providers/${enc(name)}`, { method: "DELETE" }),
  testProvider: (name: string, body: Record<string, unknown>) =>
    request<ProviderTestResult>(`/providers/${enc(name)}/test`, jsonInit("POST", body)),
  storyboard: (pid: string) =>
    request<{ storyboard: any; editable: boolean; edit_reason: string; episode_id: string }>(
      `/projects/${enc(pid)}/storyboard`,
    ),
  patchCut: (pid: string, cutId: string, patch: Record<string, unknown>) =>
    request<{ cut: CutSpec; storyboard: any }>(
      `/projects/${enc(pid)}/storyboard/cuts/${enc(cutId)}`,
      jsonInit("PATCH", { patch }),
    ),
  /** Atomic patch of several cuts (e.g. move duration from one cut to another). */
  patchCuts: (pid: string, patches: Record<string, Record<string, unknown>>) =>
    request<{ cuts: Record<string, CutSpec>; storyboard: any; diff: any[] }>(
      `/projects/${enc(pid)}/storyboard/cuts`,
      jsonInit("PATCH", { patches }),
    ),
  submitStoryboard: (pid: string) =>
    request<{ stage: string; gate: string }>(`/projects/${enc(pid)}/storyboard/submit`, {
      method: "POST",
    }),
  cuts: (pid: string) => request<CutListResponse>(`/projects/${enc(pid)}/cuts`),
  cutDetail: (pid: string, cutId: string) =>
    request<CutDetailResponse>(`/projects/${enc(pid)}/cuts/${enc(cutId)}`),
  frameContext: (pid: string, cutId: string, frame: number) =>
    request<FrameContext>(`/projects/${enc(pid)}/cuts/${enc(cutId)}/context?frame=${frame}`),
  /* ---- build stack + AI self-check（图上标注 / 一键修复） ---- */
  mechanisms: () => request<MechanismResponse>("/meta/mechanisms"),
  build: (pid: string, cutId: string, frame?: number) =>
    request<BuildResponse>(
      `/projects/${enc(pid)}/cuts/${enc(cutId)}/build${frame !== undefined ? `?frame=${frame}` : ""}`,
    ),
  cutIssues: (pid: string, cutId: string) => request<IssuesResponse>(`/projects/${enc(pid)}/cuts/${enc(cutId)}/issues`),
  scanIssues: (pid: string, cutId: string, body?: { stage?: string; drawing_ref?: string }) =>
    request<IssuesResponse>(`/projects/${enc(pid)}/cuts/${enc(cutId)}/issues/scan`, jsonInit("POST", body || {})),
  addIssue: (
    pid: string,
    cutId: string,
    body: {
      stage: string;
      drawing_ref?: string;
      file?: string;
      region?: { x: number; y: number; w: number; h: number } | null;
      title?: string;
      detail?: string;
      instruction?: string;
      severity?: string;
    },
  ) => request<IssuesResponse>(`/projects/${enc(pid)}/cuts/${enc(cutId)}/issues`, jsonInit("POST", body)),
  fixIssue: (pid: string, cutId: string, issueId: string, provider: string) =>
    request<IssuesResponse & { issue: any; fix_note?: string; rerendered?: boolean; rerender_note?: string; after_file?: string }>(
      `/projects/${enc(pid)}/cuts/${enc(cutId)}/issues/${enc(issueId)}/fix`,
      jsonInit("POST", { provider }),
    ),
  fixAllIssues: (pid: string, cutId: string, provider: string) =>
    request<IssuesResponse>(`/projects/${enc(pid)}/cuts/${enc(cutId)}/issues/fix-all`, jsonInit("POST", { provider })),
  dismissIssue: (pid: string, cutId: string, issueId: string) =>
    request<IssuesResponse>(`/projects/${enc(pid)}/cuts/${enc(cutId)}/issues/${enc(issueId)}/dismiss`, { method: "POST" }),
  selfcheck: (pid: string) => request<any>(`/projects/${enc(pid)}/selfcheck`),
  patchProduction: (pid: string, cutId: string, patch: Record<string, unknown>) =>
    request<CutState>(`/projects/${enc(pid)}/cuts/${enc(cutId)}/production`, jsonInit("PATCH", patch)),
  run: (pid: string, body: { provider?: string; auto_approve?: boolean; reviewer?: string }) =>
    request<Job>(`/projects/${enc(pid)}/run`, jsonInit("POST", body)),
  job: (jobId: string) => request<Job>(`/jobs/${enc(jobId)}`),
  review: (pid: string, body: ReviewPayload) =>
    request<ReviewRecord>(`/projects/${enc(pid)}/reviews`, jsonInit("POST", body)),
  reviews: (pid: string) => request<{ reviews: ReviewRecord[] }>(`/projects/${enc(pid)}/reviews`),
  ledger: (pid: string) => request<{ entries: any[] }>(`/projects/${enc(pid)}/ledger`),
  runs: (pid: string) => request<{ runs: any[] }>(`/projects/${enc(pid)}/runs`),
  report: (pid: string) => request<any>(`/projects/${enc(pid)}/report`),
  validate: (pid: string) =>
    request<{ ok: boolean; results: any[]; failed: number }>(`/projects/${enc(pid)}/validate`),
};

/** File URL; pass `rev` (version / updated_at) to bust the browser cache for stable paths like frames/f0000.png. */
export function fileUrl(pid: string, rel: string, rev?: string | number | null): string {
  const base = `/api/projects/${enc(pid)}/file?path=${enc(rel)}`;
  return rev === undefined || rev === null || rev === "" ? base : `${base}&v=${enc(String(rev))}`;
}
