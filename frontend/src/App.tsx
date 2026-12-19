import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { SupervisorApi } from "./api";
import type {
  AuditReport,
  BenchmarkResult,
  BenchmarkTask,
  ChatMessage,
  ConversationInfo,
  DownloadTask,
  HealthInfo,
  InferenceSettings,
  ModelInfo,
  QualityResult,
  ServerInfo,
  HfFileGroup,
} from "./types";
import { Modal } from "./Modal";
import { HarnessChat } from "./HarnessChat";
import { MarkdownMessage } from "./MarkdownMessage";

// ============================================================
// Helpers
// ============================================================

function verdictColor(v: string | undefined): string {
  if (v === "PASS") return "#0a7";
  if (v === "WARN") return "#c70";
  if (v === "FAIL") return "#c00";
  return "#888";
}

function scoreColor(score: number | null | undefined): string {
  if (score === null || score === undefined) return "#888";
  if (score >= 0.8) return "#0a7";
  if (score >= 0.5) return "#c70";
  return "#c00";
}

function relativeTime(ts: number): string {
  const diff = Date.now() / 1000 - ts;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

// ============================================================

export default function App() {
  const [api, setApi] = useState<SupervisorApi | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [servers, setServers] = useState<ServerInfo[]>([]);
  const [apiError, setApiError] = useState<string | null>(null);
  const [downloads, setDownloads] = useState<DownloadTask[]>([]);
  const [telemetry, setTelemetry] = useState<any[]>([]);

  const [sidebarTab, setSidebarTab] = useState<"chats" | "models" | "benchmarks" | "code">("chats");

  const [conversations, setConversations] = useState<ConversationInfo[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);

  const [settings, setSettings] = useState<InferenceSettings>(() => {
    const saved = localStorage.getItem("privllm_settings");
    if (saved) return JSON.parse(saved);
    return { threads: 20, ctx: 4096, maxTokens: 1024, temperature: 0.7 };
  });
  const [showSettings, setShowSettings] = useState(false);
  const [showDownload, setShowDownload] = useState(false);
  const [auditReport, setAuditReport] = useState<AuditReport | null>(null);
  const [downloadUrl, setDownloadUrl] = useState("");
  const [downloadName, setDownloadName] = useState("");

  const [hfQuery, setHfQuery] = useState("");
  const [hfResults, setHfResults] = useState<{ id: string; downloads: number; likes: number }[]>([]);
  const [hfLoading, setHfLoading] = useState(false);
  const [selectedRepo, setSelectedRepo] = useState<string | null>(null);
  const [repoFiles, setRepoFiles] = useState<HfFileGroup[]>([]);
  const [showMmproj, setShowMmproj] = useState(false);

  const [activeModel, setActiveModel] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const [pending, setPending] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [startingModel, setStartingModel] = useState<string | null>(null);

  const lastCompletedId = useRef<string | null>(null);
  const hasActiveRef = useRef(false);
  hasActiveRef.current = downloads.some(d => d.status === "downloading");

  // Benchmarks
  const [activeBenchmarkTaskId, setActiveBenchmarkTaskId] = useState<string | null>(null);
  const [activeBenchmarkStatus, setActiveBenchmarkStatus] = useState<BenchmarkTask | null>(null);
  const [showBenchmarkModal, setShowBenchmarkModal] = useState(false);
  const [showResultModal, setShowResultModal] = useState<BenchmarkResult | null>(null);
  const [showQualityResultModal, setShowQualityResultModal] = useState<QualityResult | null>(null);
  const [leaderboard, setLeaderboard] = useState<BenchmarkResult[]>([]);
  const [qualityLeaderboard, setQualityLeaderboard] = useState<QualityResult[]>([]);
  const [leaderboardLoading, setLeaderboardLoading] = useState(false);
  const [activeHarnessSessionId, setActiveHarnessSessionId] = useState<string | null>(null);

  // ---------- Persistence ----------

  useEffect(() => {
    localStorage.setItem("privllm_settings", JSON.stringify(settings));
  }, [settings]);

  // ---------- Boot ----------

  useEffect(() => {
    let isMounted = true;
    (async () => {
      try {
        const key = await invoke<string>("read_supervisor_key");
        const a = new SupervisorApi(key);
        let attempts = 0;
        while (attempts < 20) {
          try {
            await a.health();
            if (!isMounted) return;
            setApi(a);
            await refresh(a);
            await loadConversations(a);
            return;
          } catch (err) {
            attempts++;
            if (attempts >= 20) throw err;
            await new Promise(r => setTimeout(r, 500));
          }
        }
      } catch (e) {
        if (isMounted) setBootError(`Failed to connect to Supervisor: ${e}`);
      }
    })();
    return () => { isMounted = false; };
  }, []);

  // ---------- Polling ----------

  useEffect(() => {
    if (!api) return;
    let timer: any;
    const poll = async () => {
      try {
        const res = await api.getDownloads();
        setDownloads(res.downloads);
        const newlyCompleted = res.downloads.find(
          (d) => d.status === "completed" && d.id !== lastCompletedId.current
        );
        if (newlyCompleted) {
          lastCompletedId.current = newlyCompleted.id;
          refresh();
        }
      } catch {}
      const delay = hasActiveRef.current ? 1000 : 10000;
      timer = setTimeout(poll, delay);
    };
    poll();
    return () => clearTimeout(timer);
  }, [api]);

  useEffect(() => {
    if (!api) return;
    const interval = setInterval(async () => {
      try {
        const res = await api.getTelemetry();
        setTelemetry(res.sensors);
      } catch {}
    }, 1000);
    return () => clearInterval(interval);
  }, [api]);

  // Benchmark status polling (works for both perf and quality tasks)
  useEffect(() => {
    if (!api || !activeBenchmarkTaskId) return;
    let cancelled = false;
    const interval = setInterval(async () => {
      try {
        const status = await api.getBenchmarkStatus(activeBenchmarkTaskId);
        if (cancelled) return;
        setActiveBenchmarkStatus(status);

        if (status.status === "completed") {
          setActiveBenchmarkTaskId(null);
          setShowBenchmarkModal(false);
          setApiError(null);
          if (status.result) {
            // Detect task kind from the result shape
            const result = status.result as any;
            if (result.coding !== undefined || result.reasoning !== undefined) {
              // Quality result from the orchestrator (flat shape)
              // Normalize to the QualityResult shape (details wrapper)
              const normalized: QualityResult = {
                model_id: result.model_id,
                sha256: result.sha256 ?? null,
                timestamp: result.timestamp,
                coding_score: result.coding?.score ?? null,
                reasoning_score: result.reasoning?.score ?? null,
                overall_score: result.overall_score,
                details: {
                  coding: result.coding,
                  reasoning: result.reasoning,
                },
              };
              setShowQualityResultModal(normalized);
              loadLeaderboard(api);
            } else {
              // Perf result
              setShowResultModal(result as BenchmarkResult);
              loadLeaderboard(api);
            }
          }
        } else if (status.status === "error") {
          setActiveBenchmarkTaskId(null);
          setShowBenchmarkModal(false);
          setApiError(`Benchmark failed: ${status.error || "unknown error"}`);
        }
      } catch (e) {
        // If the status endpoint errors repeatedly, surface it
        console.error("Benchmark poll failed:", e);
      }
    }, 1500);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [api, activeBenchmarkTaskId]);

  // Safety: warn if benchmark progress STALLS (no change) for >3 minutes.
  // Total time can legitimately be 20-30 min for dense 27B models at 5 tok/s.
  const lastProgressRef = useRef<{ taskId: string; progress: string; ts: number } | null>(null);

  useEffect(() => {
    if (!activeBenchmarkTaskId || !activeBenchmarkStatus) {
      lastProgressRef.current = null;
      return;
    }
    const progress = activeBenchmarkStatus.progress || "";
    const now = Date.now();
    const prev = lastProgressRef.current;
    if (!prev || prev.taskId !== activeBenchmarkTaskId || prev.progress !== progress) {
      lastProgressRef.current = { taskId: activeBenchmarkTaskId, progress, ts: now };
    }
  }, [activeBenchmarkTaskId, activeBenchmarkStatus?.progress]);

  useEffect(() => {
    if (!activeBenchmarkTaskId) return;
    const interval = setInterval(() => {
      const p = lastProgressRef.current;
      if (p && p.taskId === activeBenchmarkTaskId) {
        const stalledMs = Date.now() - p.ts;
        if (stalledMs > 3 * 60 * 1000) {
          setApiError(
            `Benchmark progress has stalled for ${Math.round(stalledMs / 60000)} minutes ` +
            `(last update: "${p.progress}"). Slow dense models can take 20-30 minutes total — ` +
            `check the sidecar terminal if worried.`
          );
        }
      }
    }, 30000);
    return () => clearInterval(interval);
  }, [activeBenchmarkTaskId]);

  useEffect(() => {
    if (sidebarTab === "benchmarks" && api) {
      loadLeaderboard(api);
    }
  }, [sidebarTab, api]);

  useEffect(() => {
    scrollRef.current?.scrollTo(0, scrollRef.current.scrollHeight);
  }, [messages, pending]);

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
    }
  }, [input]);

  // ---------- Core helpers ----------

  async function refresh(a: SupervisorApi | null = api) {
    if (!a) return;
    try {
      setApiError(null);
      const [h, m, r] = await Promise.all([a.health(), a.models(), a.running()]);
      setHealth(h);
      setModels(m.models);
      setServers(r.servers);
    } catch (e) {
      setApiError(String(e));
    }
  }

  async function loadConversations(a: SupervisorApi | null = api) {
    if (!a) return;
    try {
      const res = await a.getConversations();
      setConversations(res.conversations);
    } catch {}
  }

  async function loadLeaderboard(a: SupervisorApi | null = api) {
    if (!a) return;
    try {
      setLeaderboardLoading(true);
      const [perf, qual] = await Promise.all([
        a.getLeaderboard(),
        a.getQualityLeaderboard(),
      ]);
      setLeaderboard(perf.leaderboard);
      setQualityLeaderboard(qual.leaderboard);
    } catch {
      // ignore
    } finally {
      setLeaderboardLoading(false);
    }
  }

  // ---------- Conversations ----------

  async function handleNewChat() {
    if (!api) return;
    try {
      const conv = await api.createConversation(activeModel || undefined);
      setActiveConversationId(conv.id);
      setMessages([]);
      await loadConversations();
      setSidebarTab("chats");
    } catch (e) { setApiError(String(e)); }
  }

  async function handleSelectChat(convId: string) {
    if (!api) return;
    try {
      const detail = await api.getConversation(convId);
      setActiveConversationId(detail.id);
      setMessages(detail.messages.map(m => ({ role: m.role, content: m.content })));
      if (detail.model_id) setActiveModel(detail.model_id);
    } catch (e) { setApiError(String(e)); }
  }

  async function handleDeleteChat(convId: string, e: React.MouseEvent) {
    e.stopPropagation();
    if (!api) return;
    if (!confirm("Delete this conversation?")) return;
    try {
      await api.deleteConversation(convId);
      if (activeConversationId === convId) {
        setActiveConversationId(null);
        setMessages([]);
      }
      await loadConversations();
    } catch (e) { setApiError(String(e)); }
  }

  // ---------- Models ----------

  async function handleStart(modelId: string) {
    if (!api || startingModel) return;
    setStartingModel(modelId);
    try {
      await api.startModel(modelId, { threads: settings.threads, ctx: settings.ctx });
      setActiveModel(modelId);
      if (activeConversationId) {
        await api.updateConversation(activeConversationId, modelId);
        await loadConversations();
      }
      await refresh();
      setSidebarTab("chats");
    } catch (e) { setApiError(String(e)); }
    finally { setStartingModel(null); }
  }

  async function handleStop() {
    if (!api) return;
    try {
      await api.stopAll();
      await refresh();
    } catch (e) { setApiError(String(e)); }
  }

  async function handleStopModel(serverId: string) {
    if (!api) return;
    try {
      await api.stopServer(serverId);
      await refresh();
    } catch (e) { setApiError(String(e)); }
  }

  async function handleDelete(modelId: string) {
    if (!api) return;
    if (!confirm(`Delete ${modelId}? This removes the file from disk.`)) return;
    try {
      await api.deleteModel(modelId);
      if (activeModel === modelId) setActiveModel(null);
      await refresh();
    } catch (e) { setApiError(String(e)); }
  }

  async function handleShowAudit(modelId: string, status?: string) {
    if (!api) return;

    // If already known to be un_audited, skip the API call (which returns 404)
    // and open the modal with a placeholder report
    if (status === "un_audited") {
      setAuditReport({
        model_id: modelId,
        model_path: "",
        sha256: "",
        size_bytes: 0,
        audited_at: Date.now() / 1000,
        auditor: "(not yet audited)",
        status: "un_audited",
        findings: [],
      });
      return;
    }

    try {
      const report = await api.getAudit(modelId);
      setAuditReport(report);
    } catch (e) {
      // 404 = cached report stale (file changed); show placeholder
      const errStr = String(e);
      if (errStr.includes("404") || errStr.includes("No cached audit") || errStr.includes("stale")) {
        setAuditReport({
          model_id: modelId,
          model_path: "",
          sha256: "",
          size_bytes: 0,
          audited_at: Date.now() / 1000,
          auditor: "(stale audit — file changed since last audit)",
          status: "un_audited",
          findings: [],
        });
      } else {
        setApiError(errStr);
      }
    }
  }

  // ---------- Benchmarks ----------

  async function handleQualifyPerf(modelId: string) {
    if (!api || activeBenchmarkTaskId) return;
    try {
      const task = await api.runBenchmark(modelId);
      setActiveBenchmarkStatus(task);
      setActiveBenchmarkTaskId(task.task_id);
      setShowBenchmarkModal(true);
    } catch (e) { setApiError(String(e)); }
  }

  async function handleQualifyQuality(modelId: string) {
    if (!api || activeBenchmarkTaskId) return;
    try {
      const task = await api.runQualityBenchmark(modelId, true, true);
      setActiveBenchmarkStatus(task);
      setActiveBenchmarkTaskId(task.task_id);
      setShowBenchmarkModal(true);
    } catch (e) { setApiError(String(e)); }
  }

  async function handleDeleteBenchmark(modelId: string) {
    if (!api) return;
    if (!confirm(`Clear performance benchmark for ${modelId}?`)) return;
    try {
      await api.deleteBenchmarkResult(modelId);
      await loadLeaderboard();
    } catch (e) { setApiError(String(e)); }
  }

  // ---------- Downloads ----------

  async function handleSearchHF() {
    if (!api || !hfQuery.trim()) return;
    setHfLoading(true); setHfResults([]); setSelectedRepo(null);
    try {
      const res = await api.searchHF(hfQuery);
      setHfResults(res.results);
    } catch (e) { setApiError(String(e)); } finally { setHfLoading(false); }
  }

  async function handleSelectRepo(repoId: string, includeMmproj = false) {
    if (!api) return;
    setSelectedRepo(repoId);
    setHfLoading(true);
    setRepoFiles([]);
    try {
      const res = await api.getHFFiles(repoId, includeMmproj);
      setRepoFiles(res.files);
    } catch (e) {
      setApiError(String(e));
    } finally {
      setHfLoading(false);
    }
  }

  async function handleDownloadGroup(group: HfFileGroup) {
    if (!api || !selectedRepo) return;
    if (!group.complete) {
      if (
        !confirm(
          `This model is incomplete (${group.parts.length}/${group.expected_parts} parts available). Download anyway?`
        )
      ) {
        return;
      }
    }
    try {
      for (const part of group.parts) {
        const url = `https://huggingface.co/${selectedRepo}/resolve/main/${part.filename}`;
        const saveName = part.filename.split("/").pop() || part.filename;
        await api.startDownload(url, saveName);
      }
      setShowDownload(false);
      setSelectedRepo(null);
      setRepoFiles([]);
      setHfQuery("");
    } catch (e) {
      setApiError(String(e));
    }
  }

  async function handleDownload() {
    if (!api || !downloadUrl || !downloadName) return;
    try {
      await api.startDownload(downloadUrl, downloadName);
      setShowDownload(false); setDownloadUrl(""); setDownloadName("");
    } catch (e) { setApiError(String(e)); }
  }

  // ---------- Chat ----------

  async function handleSend() {
    if (!api || !activeModel || !input.trim() || streaming) return;
    let convId = activeConversationId;
    if (!convId) {
      const conv = await api.createConversation(activeModel);
      convId = conv.id;
      setActiveConversationId(convId);
    }
    const userMsg: ChatMessage = { role: "user", content: input };
    const next = [...messages, userMsg];
    setMessages(next);
    setInput("");
    setStreaming(true);
    setPending("");
    try {
      await api.appendMessage(convId, "user", input);
      await loadConversations();
    } catch {}
    const controller = new AbortController();
    abortControllerRef.current = controller;
    let acc = "";
    try {
      for await (const chunk of api.streamChat(activeModel, next, settings.maxTokens, settings.temperature, controller.signal)) {
        acc += chunk;
        setPending(acc);
      }
      if (acc) {
        setMessages([...next, { role: "assistant", content: acc }]);
        await api.appendMessage(convId, "assistant", acc);
        await loadConversations();
      }
    } catch (e: any) {
      if (e.name === "AbortError") {
        if (acc) {
          setMessages([...next, { role: "assistant", content: acc + "\n\n*(generation stopped)*" }]);
          try { await api.appendMessage(convId, "assistant", acc + "\n\n*(generation stopped)*"); await loadConversations(); } catch {}
        }
      } else {
        setApiError(String(e));
      }
    } finally {
      setPending("");
      setStreaming(false);
      abortControllerRef.current = null;
    }
  }

  function handleStopGeneration() {
    if (abortControllerRef.current) abortControllerRef.current.abort();
  }

  // ---------- Derived: merged leaderboard ----------

  const mergedLeaderboard = (() => {
    const byModel = new Map<string, { perf?: BenchmarkResult; quality?: QualityResult }>();
    for (const p of leaderboard) {
      byModel.set(p.model_id, { ...(byModel.get(p.model_id) || {}), perf: p });
    }
    for (const q of qualityLeaderboard) {
      byModel.set(q.model_id, { ...(byModel.get(q.model_id) || {}), quality: q });
    }
    return Array.from(byModel.entries()).map(([model_id, v]) => ({ model_id, ...v }));
  })();

  // ---------- Render ----------

  if (bootError) return <div style={{ padding: 24, fontFamily: "system-ui" }}><h2>Cannot start PrivLLM</h2><pre style={{ color: "red" }}>{bootError}</pre></div>;
  if (!api) return <div style={{ padding: 24 }}>Connecting…</div>;

  return (
    <div style={{ display: "grid", gridTemplateColumns: "280px 1fr 300px", height: "100vh", fontFamily: "system-ui" }}>
      {/* Left: Sidebar */}
      <aside style={{ borderRight: "1px solid #ddd", display: "flex", flexDirection: "column", background: "#fcfcfc" }}>
        <div style={{ display: "flex", borderBottom: "1px solid #ddd" }}>
          <button onClick={() => setSidebarTab("chats")} style={{ flex: 1, padding: "10px 4px", background: sidebarTab === "chats" ? "#fff" : "#eee", border: "none", borderBottom: sidebarTab === "chats" ? "2px solid #036" : "none", cursor: "pointer", fontWeight: "bold", fontSize: 11 }}>Chats</button>
          <button onClick={() => setSidebarTab("models")} style={{ flex: 1, padding: "10px 4px", background: sidebarTab === "models" ? "#fff" : "#eee", border: "none", borderBottom: sidebarTab === "models" ? "2px solid #036" : "none", cursor: "pointer", fontWeight: "bold", fontSize: 11 }}>Models</button>
          <button onClick={() => setSidebarTab("benchmarks")} style={{ flex: 1, padding: "10px 4px", background: sidebarTab === "benchmarks" ? "#fff" : "#eee", border: "none", borderBottom: sidebarTab === "benchmarks" ? "2px solid #036" : "none", cursor: "pointer", fontWeight: "bold", fontSize: 11 }}>Bench</button>
          <button onClick={() => setSidebarTab("code")} style={{ flex: 1, padding: "10px 4px", background: sidebarTab === "code" ? "#fff" : "#eee", border: "none", borderBottom: sidebarTab === "code" ? "2px solid #036" : "none", cursor: "pointer", fontWeight: "bold", fontSize: 11 }}>Code</button>
        </div>

        <div style={{ flex: 1, overflowY: "auto", padding: 12 }}>
          {/* === CHATS === */}
          {sidebarTab === "code" && (
            <div style={{ fontSize: 12, color: "#666" }}>
              <div style={{ marginBottom: 8, fontWeight: "bold" }}>Harness</div>
              <div>Select a session in the main panel or click + New Session.</div>
            </div>
          )}
          {sidebarTab === "chats" && (
            <>
              <button onClick={handleNewChat} style={{ ...btnStyle, width: "100%", padding: 8, marginBottom: 12, background: "#eef", borderColor: "#ccf" }}>+ New Chat</button>
              {conversations.map((c) => (
                <div key={c.id} onClick={() => handleSelectChat(c.id)} style={{ padding: "8px 4px", borderBottom: "1px solid #eee", cursor: "pointer", background: activeConversationId === c.id ? "#e6f0ff" : "transparent", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div style={{ flex: 1, overflow: "hidden" }}>
                    <div style={{ fontSize: 13, fontWeight: activeConversationId === c.id ? "bold" : "normal", whiteSpace: "nowrap", textOverflow: "ellipsis", overflow: "hidden" }}>{c.title}</div>
                    <div style={{ fontSize: 11, color: "#888" }}>{c.message_count} msgs</div>
                  </div>
                  <button onClick={(e) => handleDeleteChat(c.id, e)} style={{ background: "none", border: "none", cursor: "pointer", color: "#c00", padding: "0 4px", fontSize: 16 }} title="Delete">×</button>
                </div>
              ))}
            </>
          )}

          {/* === MODELS === */}
          {sidebarTab === "models" && (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>Models</h2>
                <button onClick={() => setShowDownload(true)} style={{ ...btnStyle, background: "#eef", borderColor: "#ccf" }}>Download</button>
              </div>
              {models.map((m) => {
                  const runningServer = servers.find(s => s.model_id === m.id && s.status === "ready");
                  const isRunning = !!runningServer;
                  const isLoading = startingModel === m.id;                  return (
                      <div key={m.id} style={{ padding: "8px 0", borderBottom: "1px solid #eee" }}>
                          <div style={{ fontWeight: 600, fontSize: 13, wordBreak: "break-all" }}>
                              {m.id}
                              {isRunning && (
                                  <span style={{ color: "#0a7", fontSize: 11, marginLeft: 6, fontWeight: "normal" }}>
                                      ● running
                                  </span>
                              )}
                          </div>
                          <div style={{ fontSize: 11, color: "#555", marginTop: 2, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                              <span>
                                  {(m.size_bytes / 1e9).toFixed(2)} GB
                                  {m.is_split ? ` · ${m.parts_count ?? "?"} parts` : ""}
                              </span>
                              <span
                                  onClick={() => handleShowAudit(m.id, m.audit_status)}
                                  style={{
                                      cursor: "pointer",
                                      textDecoration: "underline",
                                      color: m.audit_status === "pass" ? "#0a7" : m.audit_status === "warn" ? "#c70" : m.audit_status === "fail" ? "#c00" : "#888",
                                  }}
                                  title="Click for audit details"
                              >
                                  {m.audit_status}
                              </span>
                          </div>
                          <div style={{ display: "flex", gap: 6, marginTop: 6, flexWrap: "wrap" }}>
                          {isRunning && runningServer ? (
                              <button
                                  onClick={() => handleStopModel(runningServer.id)}
                                  style={{ ...btnStyle, background: "#fee", borderColor: "#fbb", color: "#c00" }}
                                  title="Stop this model"
                              >
                                  Stop
                              </button>
                          ) : (
                              <button
                                  onClick={() => handleStart(m.id)}
                                  disabled={m.audit_status === "fail" || startingModel !== null}
                                  style={btnStyle}
                              >
                                  {isLoading ? "Loading..." : "Start"}
                              </button>
                          )}
                              <button
                                  onClick={() => handleQualifyPerf(m.id)}
                                  disabled={m.audit_status === "fail" || !!activeBenchmarkTaskId || isRunning || isLoading}
                                  style={{ ...btnStyle, background: "#f0f4ff", borderColor: "#ccf" }}
                              >Qualify</button>
                              <button
                                  onClick={() => handleQualifyQuality(m.id)}
                                  disabled={m.audit_status === "fail" || !!activeBenchmarkTaskId || isRunning || isLoading}
                                  style={{ ...btnStyle, background: "#f0fff0", borderColor: "#8c8" }}
                              >Test Quality</button>
                              <button
                                  onClick={() => handleDelete(m.id)}
                                  disabled={isRunning || isLoading}
                                  style={{ ...btnStyle, color: "#c00" }}
                              >Delete</button>
                          </div>
                      </div>
                  );
              })}
            </>
          )}

          {/* === BENCHMARKS === */}
          {sidebarTab === "benchmarks" && (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>Leaderboard</h2>
                <button onClick={() => loadLeaderboard()} disabled={leaderboardLoading} style={btnStyle}>{leaderboardLoading ? "…" : "Refresh"}</button>
              </div>
              {mergedLeaderboard.length === 0 && !leaderboardLoading && (
                <div style={{ fontSize: 12, color: "#888", padding: 12, background: "#f5f5f5", borderRadius: 4 }}>
                  No benchmarks yet. Go to the <b>Models</b> tab and click <b>Qualify</b> (performance) or <b>Test Quality</b> (coding + reasoning).
                </div>
              )}
              {mergedLeaderboard.map(({ model_id, perf, quality }) => (
                <div key={model_id} style={{ padding: "10px 0", borderBottom: "1px solid #eee" }}>
                  <div style={{ fontWeight: 600, fontSize: 12, wordBreak: "break-all", marginBottom: 6 }}>{model_id}</div>

                  {/* Performance row */}
                  {perf ? (
                    <div
                      onClick={() => setShowResultModal(perf)}
                      style={{ cursor: "pointer", padding: "6px 8px", background: "#f5f9ff", borderRadius: 4, marginBottom: 4, fontSize: 11 }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                        <span style={{ fontWeight: "bold", color: "#036" }}>Performance</span>
                        <span style={{ fontSize: 10, fontWeight: "bold", padding: "2px 6px", borderRadius: 3, background: verdictColor(perf.verdict), color: "#fff" }}>{perf.verdict}</span>
                      </div>
                      <div style={{ display: "flex", justifyContent: "space-between", color: "#555", marginTop: 4 }}>
                        <span>{perf.gen_speed_tps?.toFixed(1) ?? "?"} tok/s</span>
                        <span>{perf.peak_ram_mb ? `${(perf.peak_ram_mb / 1024).toFixed(1)} GB` : "?"}</span>
                        <span style={{ color: "#888" }}>{relativeTime(perf.timestamp)}</span>
                      </div>
                    </div>
                  ) : (
                    <div style={{ fontSize: 10, color: "#aaa", padding: "4px 8px", marginBottom: 4 }}>Performance: not run</div>
                  )}

                  {/* Quality row */}
                  {quality && quality.overall_score !== null ? (
                    <div
                      onClick={() => setShowQualityResultModal(quality)}
                      style={{ cursor: "pointer", padding: "6px 8px", background: "#f5fff5", borderRadius: 4, fontSize: 11 }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                        <span style={{ fontWeight: "bold", color: "#0a7" }}>Quality</span>
                        <span style={{ fontSize: 10, fontWeight: "bold", padding: "2px 6px", borderRadius: 3, background: scoreColor(quality.overall_score), color: "#fff" }}>
                          {((quality.overall_score ?? 0) * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div style={{ display: "flex", justifyContent: "space-between", color: "#555", marginTop: 4 }}>
                        <span>Coding: {quality.coding_score !== null ? `${(quality.coding_score * 100).toFixed(0)}%` : "n/a"}</span>
                        <span>Reasoning: {quality.reasoning_score !== null ? `${(quality.reasoning_score * 100).toFixed(0)}%` : "n/a"}</span>
                        <span style={{ color: "#888" }}>{relativeTime(quality.timestamp)}</span>
                      </div>
                    </div>
                  ) : (
                    <div style={{ fontSize: 10, color: "#aaa", padding: "4px 8px" }}>Quality: not run</div>
                  )}

                  <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
                    <button onClick={() => handleQualifyPerf(model_id)} disabled={!!activeBenchmarkTaskId} style={{ ...btnStyle, fontSize: 10, padding: "2px 6px" }}>Re-run Perf</button>
                    <button onClick={() => handleQualifyQuality(model_id)} disabled={!!activeBenchmarkTaskId} style={{ ...btnStyle, fontSize: 10, padding: "2px 6px" }}>Re-run Quality</button>
                    {perf && <button onClick={() => handleDeleteBenchmark(model_id)} style={{ ...btnStyle, fontSize: 10, padding: "2px 6px", color: "#c00" }}>Clear Perf</button>}
                  </div>
                </div>
              ))}
            </>
          )}
        </div>
      </aside>

      {/* Middle: Chat */}
      <main style={{ display: "flex", flexDirection: "column", height: "100vh" }}>
        {sidebarTab === "code" ? (
          <HarnessChat
            api={api}
            models={models}
            activeSessionId={activeHarnessSessionId}
            onSessionChange={setActiveHarnessSessionId}
          />
        ) : (
        <>
        <header style={{ borderBottom: "1px solid #ddd", padding: "10px 14px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <strong>{activeModel ?? "No model selected"}</strong>
            {servers.length > 0 && <span style={{ marginLeft: 10, color: "#0a7", fontSize: 12 }}>● running on {servers[0].port}</span>}
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button onClick={() => setShowSettings(true)} style={btnStyle}>Settings</button>
            <button onClick={handleStop} disabled={servers.length === 0} style={btnStyle}>Stop All</button>
          </div>
        </header>

        <div ref={scrollRef} style={{ flex: 1, overflowY: "auto", padding: 16 }}>
          {messages.length === 0 && <div style={{ textAlign: "center", color: "#888", marginTop: 40 }}>{activeModel ? "Type a message below to start chatting." : "Pick a model from the Models tab to begin."}</div>}
          {messages.map((m, i) => (
            <div key={i} style={{ marginBottom: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong style={{ color: m.role === "user" ? "#036" : "#070", textTransform: "capitalize" }}>{m.role}</strong>
                {m.role === "assistant" && (
                  <button onClick={() => navigator.clipboard.writeText(m.content)} style={{ fontSize: 11, padding: "2px 8px", cursor: "pointer", background: "#fff", border: "1px solid #ccc", borderRadius: 4 }}>Copy</button>
                )}
              </div>
              <div style={{ marginTop: 4 }}>
                {m.role === "assistant" ? <MarkdownMessage content={m.content} /> : <div style={{ whiteSpace: "pre-wrap" }}>{m.content}</div>}
              </div>
            </div>
          ))}
          {streaming && (
            <div style={{ marginBottom: 16 }}>
              <strong style={{ color: "#070" }}>Assistant</strong>
              <div style={{ marginTop: 4 }}>
                <MarkdownMessage content={pending} />
                <span style={{ opacity: 0.5 }}>▊</span>
              </div>
            </div>
          )}
        </div>

        <div style={{ borderTop: "1px solid #ddd", padding: 12, display: "flex", gap: 8, alignItems: "flex-end" }}>
          <textarea
            ref={textareaRef} value={input} onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); } }}
            placeholder={activeModel ? "Type a message… (Shift+Enter for new line)" : "Start a model first"}
            disabled={!activeModel || streaming}
            style={{ flex: 1, padding: "8px 10px", fontSize: 14, resize: "none", fontFamily: "inherit", minHeight: 40, maxHeight: 200, borderRadius: 4, border: "1px solid #ccc" }}
            rows={1}
          />
          <button
            onClick={streaming ? handleStopGeneration : handleSend}
            disabled={!activeModel || (!streaming && !input.trim())}
            style={{ ...btnStyle, height: 40, padding: "0 20px", ...(streaming ? { background: "#c00", color: "#fff", borderColor: "#c00" } : {}) }}
          >{streaming ? "Stop" : "Send"}</button>
        </div>
        </>
        )}
      </main>

      {/* Right: Sensors */}
      <aside style={{ borderLeft: "1px solid #ddd", padding: 12, background: "#fcfcfc", overflowY: "auto" }}>
        <h3 style={{ marginTop: 0, fontSize: 14, display: "flex", alignItems: "center", gap: 6 }}>
          <span style={{ display: "inline-block", width: 10, height: 10, borderRadius: "50%", background: health?.containment.active ? "#0a7" : "#c00" }} />
          Privacy Sensors
        </h3>
        {health && (
          <div style={{ lineHeight: 1.7, fontSize: 11, color: "#555", marginBottom: 16 }}>
            <div>Containment: <b style={{ color: health.containment.active ? "#0a7" : "#c00" }}>{health.containment.active ? "ACTIVE" : "INACTIVE"}</b></div>
            <div>Supervisor: v{health.version} (Elevated: {health.containment.elevated ? "yes" : "no"})</div>
          </div>
        )}
        {telemetry.length === 0 && <div style={{ fontSize: 12, color: "#888" }}>No active models to monitor.</div>}
        {telemetry.map((t: any) => (
          <div key={t.pid} style={{ marginBottom: 16, padding: 10, background: "#fff", border: "1px solid #eee", borderRadius: 6, fontSize: 11 }}>
            <div style={{ fontWeight: "bold", fontSize: 12, marginBottom: 6, wordBreak: "break-all" }}>{t.model_id}</div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              <div><div style={{ color: "#666" }}>Disk Read</div><div style={{ fontFamily: "monospace" }}>{(t.disk_read_bytes / 1024 / 1024).toFixed(1)} MB</div></div>
              <div><div style={{ color: "#666" }}>Disk Write</div><div style={{ fontFamily: "monospace" }}>{(t.disk_write_bytes / 1024 / 1024).toFixed(1)} MB</div></div>
            </div>
            <div style={{ marginTop: 8, paddingTop: 8, borderTop: "1px solid #eee", color: "#0a7", fontSize: 10, fontWeight: "bold" }}>● {t.loopback_count} Loopback Socket(s) — Secure</div>
            <div style={{ marginTop: 4, color: "#888", fontSize: 9 }}>Kill switch: ARMED</div>
          </div>
        ))}
        {downloads.filter(d => d.status === "downloading").length > 0 && (
          <div style={{ marginTop: 24 }}>
            <h4 style={{ margin: "0 0 8px", fontSize: 13 }}>Active Downloads</h4>
            {downloads.filter(d => d.status === "downloading").map(d => {
              const pct = d.total_bytes > 0 ? Math.round((d.downloaded_bytes / d.total_bytes) * 100) : 0;
              return (
                <div key={d.id} style={{ fontSize: 12, marginBottom: 8 }}>
                  <div style={{ textOverflow: "ellipsis", overflow: "hidden", whiteSpace: "nowrap" }}>{d.filename}</div>
                  <div style={{ background: "#eee", height: 6, borderRadius: 3, marginTop: 4, overflow: "hidden" }}><div style={{ background: "#0a7", height: "100%", width: `${pct}%`, transition: "width 0.2s" }} /></div>
                  <div style={{ color: "#666", fontSize: 10, textAlign: "right", marginTop: 2 }}>{pct}%</div>
                </div>
              );
            })}
          </div>
        )}
        {apiError && <div style={{ marginTop: 16, padding: 8, background: "#fee", border: "1px solid #fbb", fontSize: 12 }}><strong>Error:</strong> {apiError}</div>}
      </aside>

      {/* ===== MODALS ===== */}

      {showSettings && (
        <Modal title="Inference Settings" onClose={() => setShowSettings(false)}>
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <label>CPU Threads (1-28):<input type="number" value={settings.threads} onChange={(e) => setSettings({ ...settings, threads: parseInt(e.target.value) || 1 })} style={{ marginLeft: 8 }} /></label>
            <label>Context Size (tokens):<input type="number" value={settings.ctx} onChange={(e) => setSettings({ ...settings, ctx: parseInt(e.target.value) || 512 })} style={{ marginLeft: 8 }} /></label>
            <label>Max Tokens:<input type="number" value={settings.maxTokens} onChange={(e) => setSettings({ ...settings, maxTokens: parseInt(e.target.value) || 128 })} style={{ marginLeft: 8 }} /></label>
            <label>Temperature:<input type="number" step="0.1" value={settings.temperature} onChange={(e) => setSettings({ ...settings, temperature: parseFloat(e.target.value) || 0 })} style={{ marginLeft: 8 }} /></label>
          </div>
        </Modal>
      )}

      {showDownload && (
        <Modal title="Add Model" onClose={() => setShowDownload(false)}>
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div style={{ background: "#f9f9f9", padding: 12, borderRadius: 6, border: "1px solid #eee" }}>
              <h4 style={{ margin: "0 0 8px" }}>Search Hugging Face</h4>
              <div style={{ display: "flex", gap: 8 }}>
                <input type="text" placeholder="e.g. qwen2.5 gguf" value={hfQuery} onChange={(e) => setHfQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && handleSearchHF()} style={{ flex: 1, padding: 8, borderRadius: 4, border: "1px solid #ccc" }} />
                <button onClick={handleSearchHF} disabled={hfLoading || !hfQuery.trim()} style={btnStyle}>{hfLoading && !selectedRepo ? "Searching..." : "Search"}</button>
              </div>
              {hfResults.length > 0 && !selectedRepo && (
                <div style={{ marginTop: 12, maxHeight: 200, overflowY: "auto" }}>
                  {hfResults.map(r => (
                    <div key={r.id} onClick={() => handleSelectRepo(r.id)} style={{ padding: "8px 4px", borderBottom: "1px solid #eee", cursor: "pointer", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontWeight: 500, fontSize: 13, wordBreak: "break-all" }}>{r.id}</span>
                      <span style={{ fontSize: 11, color: "#888", whiteSpace: "nowrap", marginLeft: 8 }}>⬇ {r.downloads.toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              )}
              {selectedRepo && (
                <div style={{ marginTop: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <button
                      onClick={() => { setSelectedRepo(null); setRepoFiles([]); }}
                      style={btnStyle}
                    >
                      ← Back to search
                    </button>
                    <label style={{ fontSize: 11, display: "flex", alignItems: "center", gap: 4 }}>
                      <input
                        type="checkbox"
                        checked={showMmproj}
                        onChange={(e) => {
                          const next = e.target.checked;
                          setShowMmproj(next);
                          if (selectedRepo) handleSelectRepo(selectedRepo, next);
                        }}
                      />
                      Show multimodal projectors
                    </label>
                  </div>
                  <div style={{ fontWeight: "bold", fontSize: 13, marginBottom: 8, wordBreak: "break-all" }}>
                    {selectedRepo}
                  </div>
                  {hfLoading && <div style={{ fontSize: 12, color: "#666" }}>Loading files...</div>}
                  {!hfLoading && repoFiles.length === 0 && (
                    <div style={{ fontSize: 12, color: "#c00" }}>
                      No .gguf files found in this repo.
                    </div>
                  )}
                  {repoFiles.map((g) => (
                    <div
                      key={g.id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        padding: "8px 4px",
                        borderBottom: "1px solid #eee",
                        gap: 8,
                      }}
                    >
                      <div style={{ fontSize: 12, wordBreak: "break-all", flex: 1 }}>
                        <div style={{ fontWeight: "bold" }}>
                          {g.id}
                          {g.is_mmproj && (
                            <span style={{ fontSize: 10, color: "#c70", marginLeft: 6, fontWeight: "normal" }}>
                              (projector)
                            </span>
                          )}
                        </div>
                        <div style={{ color: "#888", fontSize: 10, marginTop: 2 }}>
                          {g.quantization && (
                            <span
                              style={{
                                background: "#eef",
                                padding: "1px 5px",
                                borderRadius: 3,
                                marginRight: 6,
                                color: "#036",
                              }}
                            >
                              {g.quantization}
                            </span>
                          )}
                          {(g.total_size / 1e9).toFixed(2)} GB
                          {g.is_split && ` · ${g.parts.length}/${g.expected_parts} parts`}
                          {!g.complete && (
                            <span style={{ color: "#c00" }}> · incomplete</span>
                          )}
                        </div>
                      </div>
                      <button
                        onClick={() => handleDownloadGroup(g)}
                        disabled={!g.complete}
                        style={{
                          ...btnStyle,
                          padding: "4px 10px",
                          background: "#eef",
                          borderColor: "#ccf",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {g.is_split ? `Download (${g.parts.length})` : "Download"}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div style={{ textAlign: "center", color: "#888", fontSize: 12, margin: "4px 0" }}>— OR —</div>
            <div>
              <h4 style={{ margin: "0 0 8px" }}>Direct URL</h4>
              <label style={{ display: "block", marginBottom: 8, fontSize: 13 }}>URL:<input type="text" placeholder="https://huggingface.co/..." value={downloadUrl} onChange={(e) => setDownloadUrl(e.target.value)} style={{ width: "100%", padding: 8, marginTop: 4, borderRadius: 4, border: "1px solid #ccc" }} /></label>
              <label style={{ display: "block", marginBottom: 8, fontSize: 13 }}>Save as:<input type="text" placeholder="model.gguf" value={downloadName} onChange={(e) => setDownloadName(e.target.value)} style={{ width: "100%", padding: 8, marginTop: 4, borderRadius: 4, border: "1px solid #ccc" }} /></label>
              <button onClick={handleDownload} disabled={!downloadUrl || !downloadName} style={{ ...btnStyle, width: "100%", padding: 10 }}>Start Direct Download</button>
            </div>
          </div>
        </Modal>
      )}

      {auditReport && (
          <Modal title={`Audit Report: ${auditReport.model_id}`} onClose={() => setAuditReport(null)}>
              <div style={{ fontSize: 13 }}>
                  {auditReport.status === "un_audited" ? (
                      <>
                          <p style={{ marginBottom: 16, fontWeight: "bold" }}>
                              This model has not been audited yet.
                          </p>
                          <p style={{ marginBottom: 16 }}>
                              Click <b>Force Re-audit</b> below to run the static analysis now,
                              or click <b>Start</b> to auto-audit and load the model.
                          </p>
                          <div style={{ marginBottom: 16, fontSize: 11, color: "#888" }}>
                              Audit checks: GGUF structure, chat template for SSTI markers, tokenizer sanity.
                          </div>
                      </>
                  ) : (
                      <>
                          <p><strong>Status:</strong> <span style={{ color: auditReport.status === "pass" ? "#0a7" : auditReport.status === "warn" ? "#c70" : "#c00", fontWeight: "bold" }}>{auditReport.status.toUpperCase()}</span></p>
                          <p><strong>SHA-256:</strong> <code style={{ fontSize: 11, wordBreak: "break-all" }}>{auditReport.sha256}</code></p>
                          <h4 style={{ marginBottom: 8 }}>Findings ({auditReport.findings.length})</h4>
                          {auditReport.findings.map((f, i) => (
                              <div key={i} style={{ padding: 8, marginBottom: 8, background: "#f5f5f5", borderLeft: `4px solid ${f.severity === "fail" ? "#c00" : f.severity === "warn" ? "#c70" : "#0a7"}` }}>
                                  <div style={{ fontWeight: "bold", fontSize: 12 }}>[{f.severity.toUpperCase()}] {f.code}</div>
                                  <div style={{ marginTop: 4 }}>{f.message}</div>
                              </div>
                          ))}
                      </>
                  )}
                  <div style={{ marginTop: 16, display: "flex", gap: 8 }}>
                      <button
                          onClick={async () => {
                              if (!api || !auditReport) return;
                              try {
                                  const fresh = await api.forceReaudit(auditReport.model_id);
                                  setAuditReport(fresh);
                                  await refresh();
                              } catch (e) { setApiError(String(e)); }
                          }}
                          style={btnStyle}
                      >Force Re-audit</button>
                      <button onClick={() => setAuditReport(null)} style={btnStyle}>Close</button>
                  </div>
              </div>
          </Modal>
      )}

      {/* Benchmark Progress Modal (works for perf and quality) */}
      {showBenchmarkModal && activeBenchmarkStatus && (
        <Modal title={`Benchmarking ${activeBenchmarkStatus.model_id}`} onClose={() => setShowBenchmarkModal(false)}>
          <div style={{ padding: "20px 0" }}>
            <div style={{ fontSize: 13, color: "#555", marginBottom: 16, minHeight: 40 }}>{activeBenchmarkStatus.progress || "Starting benchmark..."}</div>
            <div style={{ background: "#eee", height: 8, borderRadius: 4, overflow: "hidden" }}>
              <div style={{ height: "100%", width: "100%", background: "linear-gradient(90deg, #036 0%, #036 40%, #4a90e2 50%, #036 60%, #036 100%)", backgroundSize: "200% 100%", animation: "benchmark-shimmer 2s linear infinite" }} />
            </div>
            <style>{`@keyframes benchmark-shimmer { 0% { background-position: 100% 0; } 100% { background-position: -100% 0; } }`}</style>
            <div style={{ marginTop: 16, fontSize: 11, color: "#888" }}>
              Performance benchmarks take 10-60s. Quality benchmarks (HumanEval + GSM8K) take 3-7 minutes depending on model size.
            </div>
          </div>
        </Modal>
      )}

      {/* Perf Result Modal */}
      {showResultModal && (
        <Modal title={`Performance Report: ${showResultModal.model_id}`} onClose={() => setShowResultModal(null)}>
          <div style={{ fontSize: 13 }}>
            <div style={{ textAlign: "center", padding: 20, marginBottom: 20, background: showResultModal.verdict === "PASS" ? "#e8f5e9" : showResultModal.verdict === "WARN" ? "#fff8e1" : "#ffebee", borderRadius: 8, border: `2px solid ${verdictColor(showResultModal.verdict)}` }}>
              <div style={{ fontSize: 32, fontWeight: "bold", color: verdictColor(showResultModal.verdict) }}>{showResultModal.verdict}</div>
              <div style={{ fontSize: 11, color: "#666", marginTop: 4 }}>Measured {new Date(showResultModal.timestamp * 1000).toLocaleString()}</div>
            </div>
            <h4 style={{ marginTop: 0, marginBottom: 8 }}>Metrics</h4>
            <table style={{ width: "100%", borderCollapse: "collapse", marginBottom: 16 }}>
              <tbody>
                {Object.entries(showResultModal.details.metrics).map(([key, m]) => (
                  <tr key={key} style={{ borderBottom: "1px solid #eee" }}>
                    <td style={{ padding: "6px 0", textTransform: "capitalize" }}>{key.replace(/_/g, " ")}</td>
                    <td style={{ padding: "6px 0", fontFamily: "monospace" }}>
                      {typeof m.value === "number" ? m.value.toFixed(2) : m.value}
                      {key === "gen_speed" && " tok/s"}
                      {key === "ttft" && " s"}
                      {key === "load_time" && " s"}
                    </td>
                    <td style={{ padding: "6px 0", textAlign: "right" }}>
                      <span style={{ fontSize: 10, fontWeight: "bold", padding: "2px 6px", borderRadius: 3, background: verdictColor(m.verdict), color: "#fff" }}>{m.verdict}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <h4 style={{ marginBottom: 8 }}>Hardware</h4>
            <div style={{ fontSize: 12, color: "#555", marginBottom: 16 }}>
              <div>Peak RAM: <b>{showResultModal.peak_ram_mb?.toFixed(1) ?? "?"} MB</b></div>
              <div>Stability: <b>{showResultModal.stability}</b></div>
            </div>
            <h4 style={{ marginBottom: 8 }}>Reproducibility</h4>
            <div style={{ fontSize: 11, color: "#666" }}>
              <div style={{ marginBottom: 4 }}>SHA-256: <code style={{ wordBreak: "break-all" }}>{showResultModal.sha256 || "n/a"}</code></div>
              <div>Prompt: <i>{showResultModal.details.prompt}</i></div>
              <div>Context: {showResultModal.details.ctx} tokens · Max tokens: {showResultModal.details.max_tokens}</div>
            </div>
          </div>
        </Modal>
      )}

      {/* Quality Result Modal */}
      {showQualityResultModal && (
        <Modal
          title={`Quality Report: ${showQualityResultModal.model_id}`}
          onClose={() => setShowQualityResultModal(null)}
        >
          <div style={{ fontSize: 13 }}>
            <div
              style={{
                textAlign: "center",
                padding: 20,
                marginBottom: 20,
                background: "#f5fff5",
                borderRadius: 8,
                border: `2px solid ${scoreColor(showQualityResultModal.overall_score)}`,
              }}
            >
              <div style={{ fontSize: 32, fontWeight: "bold", color: scoreColor(showQualityResultModal.overall_score) }}>
                {showQualityResultModal.overall_score !== null
                  ? `${(showQualityResultModal.overall_score * 100).toFixed(0)}%`
                  : "N/A"}
              </div>
              <div style={{ fontSize: 11, color: "#666", marginTop: 4 }}>
                Overall quality · Measured{" "}
                {new Date(showQualityResultModal.timestamp * 1000).toLocaleString()}
              </div>
            </div>

            <h4 style={{ marginTop: 0, marginBottom: 8 }}>Coding (HumanEval)</h4>
            {showQualityResultModal.details?.coding ? (
              <div style={{ marginBottom: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                  <span>
                    <b>{showQualityResultModal.details.coding.passed}</b>/
                    {showQualityResultModal.details.coding.total} problems passed
                  </span>
                  <span style={{ fontWeight: "bold", color: scoreColor(showQualityResultModal.details.coding.score) }}>
                    {(showQualityResultModal.details.coding.score * 100).toFixed(0)}%
                  </span>
                </div>
                {(showQualityResultModal.details.coding.problems || []).map((p, i) => (
                  <div
                    key={i}
                    style={{
                      padding: 6,
                      background: p.passed ? "#e8f5e9" : "#ffebee",
                      borderRadius: 4,
                      marginBottom: 4,
                      fontSize: 11,
                    }}
                  >
                    <span style={{ fontWeight: "bold" }}>{p.task_id}:</span>{" "}
                    {p.passed ? "PASS" : "FAIL"}
                    {p.error && (
                      <div style={{ fontSize: 10, color: "#900", marginTop: 2 }}>
                        {p.error.slice(0, 200)}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <div
                style={{
                  padding: 12,
                  background: "#fff8e1",
                  borderRadius: 4,
                  marginBottom: 16,
                  fontSize: 12,
                  color: "#666",
                }}
              >
                Coding benchmark not run. (Note: coding requires dev mode until v0.4.1 — packaged builds skip it.)
              </div>
            )}

            <h4 style={{ marginBottom: 8 }}>Reasoning (GSM8K)</h4>
            {showQualityResultModal.details?.reasoning ? (
              <div style={{ marginBottom: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                  <span>
                    <b>{showQualityResultModal.details.reasoning.correct}</b>/
                    {showQualityResultModal.details.reasoning.total} problems correct
                  </span>
                  <span style={{ fontWeight: "bold", color: scoreColor(showQualityResultModal.details.reasoning.score) }}>
                    {(showQualityResultModal.details.reasoning.score * 100).toFixed(0)}%
                  </span>
                </div>
                {(showQualityResultModal.details.reasoning.problems || []).map((p, i) => (
                  <div
                    key={i}
                    style={{
                      padding: 6,
                      background: p.correct ? "#e8f5e9" : "#ffebee",
                      borderRadius: 4,
                      marginBottom: 4,
                      fontSize: 11,
                    }}
                  >
                    <span style={{ fontWeight: "bold" }}>Q{i + 1}:</span>{" "}
                    {p.correct ? "correct" : `expected ${p.expected}, got ${p.got ?? "null"}`}
                  </div>
                ))}
              </div>
            ) : (
              <div
                style={{
                  padding: 12,
                  background: "#fff8e1",
                  borderRadius: 4,
                  marginBottom: 16,
                  fontSize: 12,
                  color: "#666",
                }}
              >
                Reasoning benchmark not run.
              </div>
            )}

            <h4 style={{ marginBottom: 8 }}>Reproducibility</h4>
            <div style={{ fontSize: 11, color: "#666", marginBottom: 16 }}>
              <div>
                SHA-256:{" "}
                <code style={{ wordBreak: "break-all" }}>
                  {showQualityResultModal.sha256 || "n/a"}
                </code>
              </div>
            </div>

            <div style={{ marginTop: 20, display: "flex", gap: 8 }}>
              <button
                onClick={() => {
                  setShowQualityResultModal(null);
                  handleQualifyQuality(showQualityResultModal.model_id);
                }}
                disabled={!!activeBenchmarkTaskId}
                style={{ ...btnStyle, padding: "8px 16px", background: "#f0fff0", borderColor: "#8c8" }}
              >
                Re-run Quality
              </button>
              <button onClick={() => setShowQualityResultModal(null)} style={{ ...btnStyle, padding: "8px 16px" }}>
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}
      
    </div>
  );
}

const btnStyle: React.CSSProperties = { padding: "4px 10px", fontSize: 12, cursor: "pointer", background: "#fff", border: "1px solid #ccc", borderRadius: 4 };