import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { SupervisorApi } from "./api";
import type {
  AuditReport,
  ChatMessage,
  ConversationInfo,
  DownloadTask,
  HealthInfo,
  InferenceSettings,
  ModelInfo,
  ServerInfo,
} from "./types";
import { Modal } from "./Modal";
import { MarkdownMessage } from "./MarkdownMessage";

export default function App() {
  const [api, setApi] = useState<SupervisorApi | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [servers, setServers] = useState<ServerInfo[]>([]);
  const [apiError, setApiError] = useState<string | null>(null);
  const [downloads, setDownloads] = useState<DownloadTask[]>([]);
  const [telemetry, setTelemetry] = useState<any[]>([]);

  // Sidebar Tabs
  const [sidebarTab, setSidebarTab] = useState<"chats" | "models">("chats");

  // Conversations State
  const [conversations, setConversations] = useState<ConversationInfo[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);

  // Settings & Modals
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

  // HF Search State
  const [hfQuery, setHfQuery] = useState("");
  const [hfResults, setHfResults] = useState<{ id: string; downloads: number; likes: number }[]>([]);
  const [hfLoading, setHfLoading] = useState(false);
  const [selectedRepo, setSelectedRepo] = useState<string | null>(null);
  const [repoFiles, setRepoFiles] = useState<{ filename: string; size: number }[]>([]);

  // Active Chat State
  const [activeModel, setActiveModel] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const [pending, setPending] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const lastCompletedId = useRef<string | null>(null);
  const hasActiveRef = useRef(false);
  hasActiveRef.current = downloads.some(d => d.status === "downloading");

  // Persistence (Settings only)
  useEffect(() => {
    localStorage.setItem("privllm_settings", JSON.stringify(settings));
  }, [settings]);

  // Boot with Retry Logic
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

  // Poll Downloads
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

  // Poll Telemetry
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

  // Auto-scroll chat
  useEffect(() => {
    scrollRef.current?.scrollTo(0, scrollRef.current.scrollHeight);
  }, [messages, pending]);

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
    }
  }, [input]);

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

  async function handleNewChat() {
    if (!api) return;
    try {
      const conv = await api.createConversation(activeModel || undefined);
      setActiveConversationId(conv.id);
      setMessages([]);
      await loadConversations();
      setSidebarTab("chats");
    } catch (e) {
      setApiError(String(e));
    }
  }

  async function handleSelectChat(convId: string) {
    if (!api) return;
    try {
      const detail = await api.getConversation(convId);
      setActiveConversationId(detail.id);
      setMessages(detail.messages.map(m => ({ role: m.role, content: m.content })));
      if (detail.model_id) setActiveModel(detail.model_id);
    } catch (e) {
      setApiError(String(e));
    }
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
    } catch (e) {
      setApiError(String(e));
    }
  }

  async function handleStart(modelId: string) {
    if (!api) return;
    try {
      await api.startModel(modelId, { threads: settings.threads, ctx: settings.ctx });
      setActiveModel(modelId);
      // Update conversation's model if one is active
      if (activeConversationId) {
        await api.updateConversation(activeConversationId, modelId);
        await loadConversations();
      }
      await refresh();
      setSidebarTab("chats");
    } catch (e) {
      setApiError(String(e));
    }
  }

  async function handleStop() {
    if (!api) return;
    try {
      await api.stopAll();
      await refresh();
    } catch (e) {
      setApiError(String(e));
    }
  }

  async function handleDelete(modelId: string) {
    if (!api) return;
    if (!confirm(`Delete ${modelId}? This removes the file from disk.`)) return;
    try {
      await api.deleteModel(modelId);
      if (activeModel === modelId) setActiveModel(null);
      await refresh();
    } catch (e) {
      setApiError(String(e));
    }
  }

  async function handleSend() {
    if (!api || !activeModel || !input.trim() || streaming) return;
    
    // Ensure we have a conversation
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

  // Other UI handlers (Audit, Download, etc.)
  async function handleShowAudit(modelId: string) {
    if (!api) return;
    try {
      const report = await api.getAudit(modelId);
      setAuditReport(report);
    } catch (e) { setApiError(String(e)); }
  }

  async function handleSearchHF() {
    if (!api || !hfQuery.trim()) return;
    setHfLoading(true); setHfResults([]); setSelectedRepo(null);
    try {
      const res = await api.searchHF(hfQuery);
      setHfResults(res.results);
    } catch (e) { setApiError(String(e)); } finally { setHfLoading(false); }
  }

  async function handleSelectRepo(repoId: string) {
    if (!api) return;
    setSelectedRepo(repoId); setHfLoading(true); setRepoFiles([]);
    try {
      const res = await api.getHFFiles(repoId);
      setRepoFiles(res.files);
    } catch (e) { setApiError(String(e)); } finally { setHfLoading(false); }
  }

  async function handleDownloadHF(filename: string) {
    if (!api || !selectedRepo) return;
    const url = `https://huggingface.co/${selectedRepo}/resolve/main/${filename}`;
    const saveName = filename.split("/").pop() || filename;
    try {
      await api.startDownload(url, saveName);
      setShowDownload(false); setSelectedRepo(null); setHfResults([]); setHfQuery("");
    } catch (e) { setApiError(String(e)); }
  }

  async function handleDownload() {
    if (!api || !downloadUrl || !downloadName) return;
    try {
      await api.startDownload(downloadUrl, downloadName);
      setShowDownload(false); setDownloadUrl(""); setDownloadName("");
    } catch (e) { setApiError(String(e)); }
  }

  if (bootError) return <div style={{ padding: 24, fontFamily: "system-ui" }}><h2>Cannot start PrivLLM</h2><pre style={{ color: "red" }}>{bootError}</pre></div>;
  if (!api) return <div style={{ padding: 24 }}>Connecting…</div>;

  return (
    <div style={{ display: "grid", gridTemplateColumns: "280px 1fr 300px", height: "100vh", fontFamily: "system-ui" }}>
      {/* Left: Sidebar */}
      <aside style={{ borderRight: "1px solid #ddd", display: "flex", flexDirection: "column", background: "#fcfcfc" }}>
        
        {/* Sidebar Tabs */}
        <div style={{ display: "flex", borderBottom: "1px solid #ddd" }}>
          <button
            onClick={() => setSidebarTab("chats")}
            style={{ flex: 1, padding: 10, background: sidebarTab === "chats" ? "#fff" : "#eee", border: "none", borderBottom: sidebarTab === "chats" ? "2px solid #036" : "none", cursor: "pointer", fontWeight: "bold" }}
          >
            Chats
          </button>
          <button
            onClick={() => setSidebarTab("models")}
            style={{ flex: 1, padding: 10, background: sidebarTab === "models" ? "#fff" : "#eee", border: "none", borderBottom: sidebarTab === "models" ? "2px solid #036" : "none", cursor: "pointer", fontWeight: "bold" }}
          >
            Models
          </button>
        </div>

        {/* Tab Content */}
        <div style={{ flex: 1, overflowY: "auto", padding: 12 }}>
          
          {sidebarTab === "chats" && (
            <>
              <button onClick={handleNewChat} style={{ ...btnStyle, width: "100%", padding: 8, marginBottom: 12, background: "#eef", borderColor: "#ccf" }}>
                + New Chat
              </button>
              {conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => handleSelectChat(c.id)}
                  style={{
                    padding: "8px 4px", borderBottom: "1px solid #eee", cursor: "pointer",
                    background: activeConversationId === c.id ? "#e6f0ff" : "transparent",
                    display: "flex", justifyContent: "space-between", alignItems: "center"
                  }}
                >
                  <div style={{ flex: 1, overflow: "hidden" }}>
                    <div style={{ fontSize: 13, fontWeight: activeConversationId === c.id ? "bold" : "normal", whiteSpace: "nowrap", textOverflow: "ellipsis", overflow: "hidden" }}>
                      {c.title}
                    </div>
                    <div style={{ fontSize: 11, color: "#888" }}>{c.message_count} msgs</div>
                  </div>
                  <button
                    onClick={(e) => handleDeleteChat(c.id, e)}
                    style={{ background: "none", border: "none", cursor: "pointer", color: "#c00", padding: "0 4px" }}
                    title="Delete"
                  >
                    ×
                  </button>
                </div>
              ))}
            </>
          )}

          {sidebarTab === "models" && (
            <>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
                <h2 style={{ margin: 0, fontSize: 16 }}>Models</h2>
                <button onClick={() => setShowDownload(true)} style={{ ...btnStyle, background: "#eef", borderColor: "#ccf" }}>Download</button>
              </div>
              {models.map((m) => (
                <div key={m.id} style={{ padding: "8px 0", borderBottom: "1px solid #eee" }}>
                  <div style={{ fontWeight: 600, fontSize: 13, wordBreak: "break-all" }}>{m.id}</div>
                  <div style={{ fontSize: 11, color: "#555", marginTop: 2, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span>{(m.size_bytes / 1e9).toFixed(2)} GB</span>
                    <span onClick={() => m.audit_status !== "un_audited" && handleShowAudit(m.id)} style={{ cursor: m.audit_status !== "un_audited" ? "pointer" : "default", textDecoration: "underline", color: m.audit_status === "pass" ? "#0a7" : m.audit_status === "warn" ? "#c70" : "#c00" }} title="Click for audit details">
                      {m.audit_status}
                    </span>
                  </div>
                  <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
                    <button onClick={() => handleStart(m.id)} disabled={m.audit_status === "fail"} style={btnStyle}>Start</button>
                    <button onClick={() => handleDelete(m.id)} style={{ ...btnStyle, color: "#c00" }}>Delete</button>
                  </div>
                </div>
              ))}
            </>
          )}
        </div>
      </aside>

      {/* Middle: Chat */}
      <main style={{ display: "flex", flexDirection: "column", height: "100vh" }}>
        <header style={{ borderBottom: "1px solid #ddd", padding: "10px 14px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <strong>{activeModel ?? "No model selected"}</strong>
            {servers.length > 0 && <span style={{ marginLeft: 10, color: "#0a7", fontSize: 12 }}>● running on {servers[0].port}</span>}
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button onClick={() => setShowSettings(true)} style={btnStyle}>Settings</button>
            <button onClick={handleStop} disabled={servers.length === 0} style={btnStyle}>Stop Model</button>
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
          >
            {streaming ? "Stop" : "Send"}
          </button>
        </div>
      </main>

      {/* Right: Privacy Sensors */}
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
              <div>
                <div style={{ color: "#666" }}>Disk Read</div>
                <div style={{ fontFamily: "monospace" }}>{(t.disk_read_bytes / 1024 / 1024).toFixed(1)} MB</div>
              </div>
              <div>
                <div style={{ color: "#666" }}>Disk Write</div>
                <div style={{ fontFamily: "monospace" }}>{(t.disk_write_bytes / 1024 / 1024).toFixed(1)} MB</div>
              </div>
            </div>
            <div style={{ marginTop: 8, paddingTop: 8, borderTop: "1px solid #eee" }}>
              <div style={{ color: "#666", fontSize: 10 }}>System Network (all processes)</div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <div>
                  <div style={{ color: "#666", fontSize: 10 }}>Sent</div>
                  <div style={{ fontFamily: "monospace" }}>{(t.net_sent_bytes_system / 1024 / 1024).toFixed(1)} MB</div>
                </div>
                <div>
                  <div style={{ color: "#666", fontSize: 10 }}>Recv</div>
                  <div style={{ fontFamily: "monospace" }}>{(t.net_recv_bytes_system / 1024 / 1024).toFixed(1)} MB</div>
                </div>
              </div>
            </div>
            <div style={{ marginTop: 8, paddingTop: 8, borderTop: "1px solid #eee", color: "#0a7", fontSize: 10, fontWeight: "bold" }}>
              ● {t.loopback_count} Loopback Socket(s) — Secure
            </div>
            <div style={{ marginTop: 4, color: "#888", fontSize: 9 }}>
              Kill switch: ARMED
            </div>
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
                  <div style={{ background: "#eee", height: 6, borderRadius: 3, marginTop: 4, overflow: "hidden" }}>
                    <div style={{ background: "#0a7", height: "100%", width: `${pct}%`, transition: "width 0.2s" }} />
                  </div>
                  <div style={{ color: "#666", fontSize: 10, textAlign: "right", marginTop: 2 }}>{pct}% ({(d.downloaded_bytes / 1e6).toFixed(0)} MB / {(d.total_bytes / 1e6).toFixed(0)} MB)</div>
                </div>
              );
            })}
          </div>
        )}

        {apiError && <div style={{ marginTop: 16, padding: 8, background: "#fee", border: "1px solid #fbb", fontSize: 12 }}><strong>Error:</strong> {apiError}</div>}
      </aside>

      {/* Modals */}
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
                  <button onClick={() => { setSelectedRepo(null); setRepoFiles([]); }} style={{ ...btnStyle, marginBottom: 8 }}>← Back to search</button>
                  <div style={{ fontWeight: "bold", fontSize: 13, marginBottom: 8, wordBreak: "break-all" }}>{selectedRepo}</div>
                  {hfLoading && <div style={{ fontSize: 12, color: "#666" }}>Loading files...</div>}
                  {!hfLoading && repoFiles.length === 0 && <div style={{ fontSize: 12, color: "#c00" }}>No .gguf files found in this repo.</div>}
                  {repoFiles.map(f => (
                    <div key={f.filename} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "6px 0", borderBottom: "1px solid #eee" }}>
                      <div style={{ fontSize: 12, wordBreak: "break-all" }}>
                        {f.filename}
                        <div style={{ color: "#888", fontSize: 10 }}>{(f.size / 1e9).toFixed(2)} GB</div>
                      </div>
                      <button onClick={() => handleDownloadHF(f.filename)} style={{ ...btnStyle, padding: "2px 8px", background: "#eef", borderColor: "#ccf" }}>Download</button>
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
            <p><strong>Status:</strong> <span style={{ color: auditReport.status === "pass" ? "#0a7" : auditReport.status === "warn" ? "#c70" : "#c00", fontWeight: "bold" }}>{auditReport.status.toUpperCase()}</span></p>
            <p><strong>SHA-256:</strong> <code style={{ fontSize: 11, wordBreak: "break-all" }}>{auditReport.sha256}</code></p>
            <h4 style={{ marginBottom: 8 }}>Findings ({auditReport.findings.length})</h4>
            {auditReport.findings.map((f, i) => (
              <div key={i} style={{ padding: 8, marginBottom: 8, background: "#f5f5f5", borderLeft: `4px solid ${f.severity === "fail" ? "#c00" : f.severity === "warn" ? "#c70" : "#0a7"}` }}>
                <div style={{ fontWeight: "bold", fontSize: 12 }}>[{f.severity.toUpperCase()}] {f.code}</div>
                <div style={{ marginTop: 4 }}>{f.message}</div>
              </div>
            ))}
          </div>
        </Modal>
      )}
    </div>
  );
}

const btnStyle: React.CSSProperties = { padding: "4px 10px", fontSize: 12, cursor: "pointer", background: "#fff", border: "1px solid #ccc", borderRadius: 4 };