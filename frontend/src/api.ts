import type {
  ChatMessage,
  DownloadTask,
  HealthInfo,
  ModelInfo,
  ServerInfo,
  AuditReport,
  ConversationInfo,
  ConversationDetail,
  BenchmarkTask,
  BenchmarkResult,
  QualityResult,
  HfFileGroup,
  HarnessSessionInfo,
  HarnessSessionStatus,
  HarnessDisplayMessage,
  HarnessTurnResponse,
} from "./types";

const BASE = "http://127.0.0.1:8079";

export class SupervisorApi {
  constructor(private apiKey: string) {}

  private async req<T>(path: string, init: RequestInit = {}): Promise<T> {
    const res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: {
        ...(init.headers || {}),
        Authorization: `Bearer ${this.apiKey}`,
        "Content-Type": "application/json",
      },
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(`${res.status} ${res.statusText}: ${text}`);
    }
    return (await res.json()) as T;
  }

  searchHF(q: string) {
    return this.req<{ results: { id: string; downloads: number; likes: number }[] }>(
      `/admin/hf/search?q=${encodeURIComponent(q)}`
    );
  }

  getHFFiles(repoId: string, includeMmproj = false) {
    const params = new URLSearchParams({
      repo_id: repoId,
      include_mmproj: String(includeMmproj),
    });
    return this.req<{ repo_id: string; files: HfFileGroup[] }>(
      `/admin/hf/files?${params.toString()}`
    );
  }

  getDownloads() {
    return this.req<{ downloads: DownloadTask[] }>("/admin/downloads");
  }

  startDownload(url: string, filename: string) {
    const params = new URLSearchParams({ url, filename });
    return this.req<DownloadTask>(`/admin/download?${params.toString()}`, { method: "POST" });
  }

  health() {
    return this.req<HealthInfo>("/health");
  }
  getTelemetry() {
    return this.req<{ sensors: any[] }>("/admin/telemetry");
  }
  models() {
    return this.req<{ models: ModelInfo[] }>("/admin/models");
  }
  running() {
    return this.req<{ servers: ServerInfo[] }>("/admin/running");
  }
  getAudit(modelId: string) {
    return this.req<AuditReport>(`/admin/audit/${encodeURIComponent(modelId)}`);
  }

  forceReaudit(modelId: string) {
    return this.req<AuditReport>(
      `/admin/audit/${encodeURIComponent(modelId)}?force=true`,
      { method: "POST" }
    );
  }

  deleteModel(modelId: string) {
    return this.req<{ status: string }>(
      `/admin/models/${encodeURIComponent(modelId)}`,
      { method: "DELETE" }
    );
  }

  // --- LIQE Benchmarks ---
  runBenchmark(modelId: string) {
    return this.req<BenchmarkTask>(
      `/admin/benchmarks/run?model_id=${encodeURIComponent(modelId)}`,
      { method: "POST" }
    );
  }

  getBenchmarkStatus(taskId: string) {
    return this.req<BenchmarkTask>(
      `/admin/benchmarks/status/${encodeURIComponent(taskId)}`
    );
  }

  getBenchmarkResult(modelId: string) {
    return this.req<BenchmarkResult>(
      `/admin/benchmarks/results/${encodeURIComponent(modelId)}`
    );
  }

  getLeaderboard() {
    return this.req<{ leaderboard: BenchmarkResult[] }>(
      "/admin/benchmarks/leaderboard"
    );
  }

  deleteBenchmarkResult(modelId: string) {
    return this.req<{ deleted: number; model_id: string }>(
      `/admin/benchmarks/results/${encodeURIComponent(modelId)}`,
      { method: "DELETE" }
    );
  }

  startModel(id: string, settings?: { threads?: number; ctx?: number }) {
    let url = `/admin/start/${encodeURIComponent(id)}?reuse_if_running=false`;
    if (settings?.threads) url += `&threads=${settings.threads}`;
    if (settings?.ctx) url += `&ctx=${settings.ctx}`;
    return this.req<{ server_id: string; port: number }>(url, { method: "POST" });
  }

  stopAll() {
    return this.req<{ stopped: number }>("/admin/stop-all", { method: "POST" });
  }

  stopServer(serverId: string) {
    return this.req<{ status: string; server_id: string }>(
      `/admin/stop/${encodeURIComponent(serverId)}`,
      { method: "POST" }
    );
  }

  // --- Conversations ---
  getConversations() {
    return this.req<{ conversations: ConversationInfo[] }>("/admin/conversations");
  }

  createConversation(modelId?: string) {
    const params = new URLSearchParams();
    if (modelId) params.append("model_id", modelId);
    return this.req<ConversationInfo>(`/admin/conversations?${params.toString()}`, { method: "POST" });
  }

  getConversation(id: string) {
    return this.req<ConversationDetail>(`/admin/conversations/${id}`);
  }

  deleteConversation(id: string) {
    return this.req<{ status: string }>(`/admin/conversations/${id}`, { method: "DELETE" });
  }

  updateConversation(id: string, modelId?: string, title?: string) {
    const params = new URLSearchParams();
    if (modelId) params.append("model_id", modelId);
    if (title) params.append("title", title);
    return this.req<{ status: string; id: string }>(
      `/admin/conversations/${id}?${params.toString()}`,
      { method: "PATCH" }
    );
  }

  appendMessage(convId: string, role: string, content: string) {
    const params = new URLSearchParams({ role, content });
    return this.req<{ id: number }>(`/admin/conversations/${convId}/messages?${params.toString()}`, { method: "POST" });
  }

  // --- Quality Benchmarks ---
  runQualityBenchmark(modelId: string, includeCoding = true, includeReasoning = true) {
    const params = new URLSearchParams({
      model_id: modelId,
      include_coding: String(includeCoding),
      include_reasoning: String(includeReasoning),
    });
    return this.req<BenchmarkTask>(
      `/admin/benchmarks/run-quality?${params.toString()}`,
      { method: "POST" }
    );
  }

  getQualityResult(modelId: string) {
    return this.req<QualityResult>(
      `/admin/benchmarks/quality/${encodeURIComponent(modelId)}`
    );
  }

  getQualityLeaderboard() {
    return this.req<{ leaderboard: QualityResult[] }>(
      "/admin/benchmarks/quality-leaderboard"
    );
  }

  // --- Harness ---
  createHarnessSession(modelId: string, workingDir: string) {
    const params = new URLSearchParams({
      model_id: modelId,
      working_dir: workingDir,
    });
    return this.req<{ session_id: string; port: number; model_id: string }>(
      `/harness/sessions?${params.toString()}`,
      { method: "POST" }
    );
  }

  listHarnessSessions() {
    return this.req<{
      active: HarnessSessionInfo[];
      historical: HarnessSessionInfo[];
    }>("/harness/sessions/all");
  }

  getHarnessStatus(sessionId: string) {
    return this.req<HarnessSessionStatus>(
      `/harness/sessions/${encodeURIComponent(sessionId)}/status`
    );
  }

  getHarnessMessages(sessionId: string) {
    return this.req<{
      session_id: string;
      messages: HarnessDisplayMessage[];
    }>(`/harness/sessions/${encodeURIComponent(sessionId)}/messages`);
  }

  sendHarnessMessage(sessionId: string, message: string) {
    const params = new URLSearchParams({ message });
    return this.req<HarnessTurnResponse>(
      `/harness/sessions/${encodeURIComponent(sessionId)}/turn?${params.toString()}`,
      { method: "POST" }
    );
  }

  compactHarnessSession(sessionId: string) {
    return this.req<{
      compacted: boolean;
      messages_before?: number;
      messages_after?: number;
      summary_est_tokens?: number;
      reason?: string;
      error?: string;
    }>(`/harness/sessions/${encodeURIComponent(sessionId)}/compact`, {
      method: "POST",
    });
  }

  resumeHarnessSession(sessionId: string) {
    return this.req<{ session_id: string; status: string; port?: number }>(
      `/harness/sessions/${encodeURIComponent(sessionId)}/resume`,
      { method: "POST" }
    );
  }

  closeHarnessSession(sessionId: string) {
    return this.req<{ status: string; session_id: string }>(
      `/harness/sessions/${encodeURIComponent(sessionId)}`,
      { method: "DELETE" }
    );
  }

  async *streamChat(
    model: string,
    messages: ChatMessage[],
    maxTokens: number = 1024,
    temperature: number = 0.7,
    signal?: AbortSignal,
  ): AsyncGenerator<string, void, unknown> {
    const res = await fetch(`${BASE}/v1/chat/completions`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${this.apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model,
        messages,
        max_tokens: maxTokens,
        temperature,
        stream: true,
      }),
      signal,
    });
    if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
    
    const reader = res.body!.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        const t = line.trim();
        if (!t.startsWith("data: ")) continue;
        const payload = t.slice(6).trim();
        if (payload === "[DONE]") return;
        try {
          const obj = JSON.parse(payload);
          const delta: string | undefined =
            obj.choices?.[0]?.delta?.content;
          if (delta) yield delta;
        } catch {
          /* malformed SSE line, skip */
        }
      }
    }
  }
}