import { useEffect, useRef, useState } from "react";
import { SupervisorApi } from "./api";
import type {
  HarnessDisplayMessage,
  HarnessSessionInfo,
  HarnessSessionStatus,
  HarnessToolCall,
} from "./types";
import { MarkdownMessage } from "./MarkdownMessage";
import { Modal } from "./Modal";

const btnStyle: React.CSSProperties = {
  padding: "4px 10px",
  fontSize: 12,
  cursor: "pointer",
  background: "#fff",
  border: "1px solid #ccc",
  borderRadius: 4,
};

function summarizeArgs(name: string, args: Record<string, any>): string {
  if (name === "bash") return `command="${String(args.command ?? "").slice(0, 50)}"`;
  if (name === "read_file") return `path="${args.path ?? ""}"`;
  if (name === "search") return `pattern="${args.pattern ?? ""}"`;
  if (name === "edit_file") return `path="${args.path ?? ""}"`;
  if (name === "write_file") return `path="${args.path ?? ""}"`;
  return "";
}

function ToolCallRow({ tc }: { tc: HarnessToolCall }) {
  const [open, setOpen] = useState(false);
  const isError = tc.result_preview.startsWith('{"error"');
  return (
    <div
      style={{
        padding: "4px 8px",
        background: isError ? "#fef2f2" : "#f0fdf4",
        border: `1px solid ${isError ? "#fecaca" : "#bbf7d0"}`,
        borderRadius: 4,
        marginBottom: 4,
        fontSize: 12,
      }}
    >
      <div
        onClick={() => setOpen(!open)}
        style={{ cursor: "pointer", display: "flex", alignItems: "center", gap: 6 }}
      >
        <span style={{ color: isError ? "#c00" : "#0a7", fontWeight: "bold" }}>
          {isError ? "✗" : "✓"}
        </span>
        <span style={{ fontWeight: "bold" }}>{tc.name}</span>
        <span style={{ color: "#666", fontSize: 11, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1 }}>
          {summarizeArgs(tc.name, tc.args)}
        </span>
        <span style={{ color: "#888", fontSize: 10 }}>{open ? "▴" : "▾"}</span>
      </div>
      {open && (
        <pre
          style={{
            marginTop: 4,
            fontSize: 10,
            background: "#fff",
            padding: 6,
            borderRadius: 3,
            overflow: "auto",
            maxHeight: 200,
            whiteSpace: "pre-wrap",
            wordBreak: "break-all",
          }}
        >
          {tc.result_preview || "(empty)"}
        </pre>
      )}
    </div>
  );
}

function MessageRow({ msg }: { msg: HarnessDisplayMessage }) {
  return (
    <div style={{ marginBottom: 16 }}>
      <div
        style={{
          fontSize: 11,
          fontWeight: "bold",
          textTransform: "uppercase",
          color: msg.role === "user" ? "#036" : "#070",
          marginBottom: 4,
        }}
      >
        {msg.role}
      </div>
      {msg.content && (
        <div style={{ marginBottom: 6 }}>
          {msg.role === "assistant" ? (
            <MarkdownMessage content={msg.content} />
          ) : (
            <div style={{ whiteSpace: "pre-wrap", fontSize: 13 }}>{msg.content}</div>
          )}
        </div>
      )}
      {msg.tool_calls && msg.tool_calls.length > 0 && (
        <div style={{ marginTop: 4 }}>
          {msg.tool_calls.map((tc, i) => (
            <ToolCallRow key={i} tc={tc} />
          ))}
        </div>
      )}
    </div>
  );
}

export function HarnessChat({
  api,
  models,
  activeSessionId,
  onSessionChange,
}: {
  api: SupervisorApi;
  models: { id: string }[];
  activeSessionId: string | null;
  onSessionChange: (id: string | null) => void;
}) {
  const [sessions, setSessions] = useState<{
    active: HarnessSessionInfo[];
    historical: HarnessSessionInfo[];
  }>({ active: [], historical: [] });

  const [status, setStatus] = useState<HarnessSessionStatus | null>(null);
  const [messages, setMessages] = useState<HarnessDisplayMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [sendStart, setSendStart] = useState<number | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [showNewModal, setShowNewModal] = useState(false);
  const [newModel, setNewModel] = useState(models[0]?.id || "");
  const [newDir, setNewDir] = useState("C:/Dev/privllm");
  const [creating, setCreating] = useState(false);

  const scrollRef = useRef<HTMLDivElement>(null);

  // Load sessions list on mount
  useEffect(() => {
    refreshSessions();
    const interval = setInterval(refreshSessions, 5000);
    return () => clearInterval(interval);
  }, [api]);

  // Load status + messages when active session changes
  useEffect(() => {
    if (!activeSessionId) {
      setStatus(null);
      setMessages([]);
      return;
    }
    (async () => {
      try {
        const [s, m] = await Promise.all([
          api.getHarnessStatus(activeSessionId),
          api.getHarnessMessages(activeSessionId),
        ]);
        setStatus(s);
        setMessages(m.messages);
      } catch (e) {
        setError(String(e));
      }
    })();
  }, [activeSessionId, api]);

  // Elapsed timer during send
  useEffect(() => {
    if (!sending || sendStart === null) {
      setElapsed(0);
      return;
    }
    const t = setInterval(() => setElapsed(Math.round((Date.now() - sendStart) / 1000)), 500);
    return () => clearInterval(t);
  }, [sending, sendStart]);

  // Auto-scroll
  useEffect(() => {
    scrollRef.current?.scrollTo(0, scrollRef.current.scrollHeight);
  }, [messages, sending]);

  async function refreshSessions() {
    try {
      const data = await api.listHarnessSessions();
      setSessions(data);
    } catch {
      /* ignore */
    }
  }

  async function handleSelectSession(id: string) {
    onSessionChange(id);
    setError(null);
  }

  async function handleResumeHistorical(id: string) {
    setError(null);
    try {
      await api.resumeHarnessSession(id);
      onSessionChange(id);
      await refreshSessions();
    } catch (e) {
      setError(`Resume failed: ${e}`);
    }
  }

  async function handleCreate() {
    if (!newModel) return;
    setCreating(true);
    setError(null);
    try {
      const res = await api.createHarnessSession(newModel, newDir);
      onSessionChange(res.session_id);
      await refreshSessions();
      setShowNewModal(false);
    } catch (e) {
      setError(`Create failed: ${e}`);
    } finally {
      setCreating(false);
    }
  }

  async function handleSend() {
    if (!activeSessionId || !input.trim() || sending) return;
    const msg = input;
    setInput("");
    setSending(true);
    setSendStart(Date.now());
    setError(null);

    // Optimistically append user message
    setMessages((prev) => [...prev, { role: "user", content: msg }]);

    try {
      const res = await api.sendHarnessMessage(activeSessionId, msg);
      // Merge tool_calls + response into a display assistant message
      const assistantMsg: HarnessDisplayMessage = {
        role: "assistant",
        content: res.response || (res.error ? `[error] ${res.error}` : ""),
        tool_calls: res.tool_calls,
      };
      setMessages((prev) => [...prev, assistantMsg]);
      if (res.requires_compact) {
        setError("Context nearly full. Click Compact to continue.");
      }
      // Refresh status for updated turn count / context
      const s = await api.getHarnessStatus(activeSessionId);
      setStatus(s);
    } catch (e) {
      setError(`Send failed: ${e}`);
    } finally {
      setSending(false);
      setSendStart(null);
    }
  }

  async function handleCompact() {
    if (!activeSessionId) return;
    setError(null);
    try {
      const res = await api.compactHarnessSession(activeSessionId);
      if (res.compacted) {
        // Reload messages + status
        const [s, m] = await Promise.all([
          api.getHarnessStatus(activeSessionId),
          api.getHarnessMessages(activeSessionId),
        ]);
        setStatus(s);
        setMessages(m.messages);
      } else {
        setError(res.reason || res.error || "Compaction not performed");
      }
    } catch (e) {
      setError(`Compact failed: ${e}`);
    }
  }

  async function handleClose(sessionId: string) {
    if (!confirm("Close this harness session? (It stays in history and can be resumed.)")) return;
    try {
      await api.closeHarnessSession(sessionId);
      if (activeSessionId === sessionId) onSessionChange(null);
      await refreshSessions();
    } catch (e) {
      setError(`Close failed: ${e}`);
    }
  }

  // No active session selected — show session list + create button
  if (!activeSessionId) {
    return (
      <div style={{ flex: 1, padding: 24, overflowY: "auto" }}>
        <h2 style={{ marginTop: 0 }}>Harness — Local Coding Agent</h2>
        <p style={{ color: "#666", fontSize: 13 }}>
          Create or resume a session. The harness will spawn its own llama-server (30s load).
        </p>
        <button
          onClick={() => setShowNewModal(true)}
          style={{ ...btnStyle, background: "#eef", borderColor: "#ccf", padding: "8px 16px", fontSize: 13 }}
        >
          + New Session
        </button>

        {error && (
          <div style={{ marginTop: 12, padding: 8, background: "#fee", border: "1px solid #fbb", borderRadius: 4, fontSize: 12 }}>
            {error}
          </div>
        )}

        {sessions.active.length > 0 && (
          <>
            <h3 style={{ marginTop: 24 }}>Active ({sessions.active.length})</h3>
            {sessions.active.map((s) => (
              <SessionRow
                key={s.session_id}
                s={s}
                onClick={() => handleSelectSession(s.session_id)}
                onClose={() => handleClose(s.session_id)}
              />
            ))}
          </>
        )}

        {sessions.historical.length > 0 && (
          <>
            <h3 style={{ marginTop: 24 }}>Historical ({sessions.historical.length})</h3>
            {sessions.historical.map((s) => (
              <SessionRow
                key={s.session_id}
                s={s}
                onClick={() => handleResumeHistorical(s.session_id)}
                onClose={() => {}}
              />
            ))}
          </>
        )}

        {showNewModal && (
          <Modal title="New Harness Session" onClose={() => setShowNewModal(false)}>
            <div style={{ display: "flex", flexDirection: "column", gap: 12, fontSize: 13 }}>
              <label>
                Model:
                <select
                  value={newModel}
                  onChange={(e) => setNewModel(e.target.value)}
                  style={{ width: "100%", padding: 6, marginTop: 4 }}
                >
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.id}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Working directory:
                <input
                  value={newDir}
                  onChange={(e) => setNewDir(e.target.value)}
                  style={{ width: "100%", padding: 6, marginTop: 4, fontFamily: "monospace" }}
                />
              </label>
              <p style={{ fontSize: 11, color: "#888", margin: 0 }}>
                ⚠ Creating a session spawns a llama-server (~30s load). If a chat model is running, stop it first (Models tab → Stop All) to avoid RAM duplication.
              </p>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  onClick={handleCreate}
                  disabled={creating || !newModel}
                  style={{ ...btnStyle, background: "#eef", borderColor: "#ccf", padding: "6px 16px" }}
                >
                  {creating ? "Starting llama-server (~30s)..." : "Create"}
                </button>
                <button onClick={() => setShowNewModal(false)} style={btnStyle}>
                  Cancel
                </button>
              </div>
            </div>
          </Modal>
        )}
      </div>
    );
  }

  // Active session selected — show chat
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100vh" }}>
      <header
        style={{
          borderBottom: "1px solid #ddd",
          padding: "10px 14px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: 12,
        }}
      >
        <div>
          <strong style={{ fontFamily: "monospace" }}>
            {activeSessionId.slice(0, 8)}
          </strong>
          {status && (
            <>
              <span style={{ marginLeft: 10, color: "#555" }}>{status.model_id}</span>
              <span style={{ marginLeft: 10, color: "#888" }}>
                {status.turns_used} turns · {(status.last_prompt_tokens / 1000).toFixed(1)}K / 16K ctx
              </span>
            </>
          )}
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={handleCompact} style={btnStyle}>
            Compact
          </button>
          <button onClick={() => handleClose(activeSessionId)} style={{ ...btnStyle, color: "#c00" }}>
            Close
          </button>
          <button onClick={() => onSessionChange(null)} style={btnStyle}>
            ← Sessions
          </button>
        </div>
      </header>

      {error && (
        <div style={{ padding: 8, background: "#fee", border: "1px solid #fbb", fontSize: 12 }}>
          {error}
        </div>
      )}

      <div ref={scrollRef} style={{ flex: 1, overflowY: "auto", padding: 16 }}>
        {messages.length === 0 && (
          <div style={{ color: "#888", textAlign: "center", marginTop: 40 }}>
            Session ready. Type a message to start.
          </div>
        )}
        {messages.map((m, i) => (
          <MessageRow key={i} msg={m} />
        ))}
        {sending && (
          <div style={{ marginTop: 8, color: "#666", fontSize: 12, fontStyle: "italic" }}>
            ⏳ Running... ({elapsed}s elapsed — agent may call multiple tools)
          </div>
        )}
      </div>

      <div style={{ borderTop: "1px solid #ddd", padding: 12, display: "flex", gap: 8 }}>
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSend();
            }
          }}
          placeholder={sending ? "Waiting for agent..." : "Type a message... (Enter to send)"}
          disabled={sending}
          rows={1}
          style={{
            flex: 1,
            padding: "8px 10px",
            fontSize: 13,
            resize: "none",
            minHeight: 40,
            maxHeight: 200,
            borderRadius: 4,
            border: "1px solid #ccc",
            fontFamily: "inherit",
          }}
        />
        <button
          onClick={handleSend}
          disabled={sending || !input.trim()}
          style={{
            ...btnStyle,
            height: 40,
            padding: "0 20px",
            ...(sending ? { background: "#ddd", cursor: "not-allowed" } : {}),
          }}
        >
          {sending ? "..." : "Send"}
        </button>
      </div>
    </div>
  );
}

function SessionRow({
  s,
  onClick,
  onClose,
}: {
  s: HarnessSessionInfo;
  onClick: () => void;
  onClose: () => void;
}) {
  return (
    <div
      style={{
        padding: "10px 12px",
        borderBottom: "1px solid #eee",
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        cursor: "pointer",
      }}
      onClick={onClick}
    >
      <div style={{ flex: 1 }}>
        <div style={{ fontFamily: "monospace", fontSize: 12, fontWeight: "bold" }}>
          {s.session_id.slice(0, 8)}
        </div>
        <div style={{ fontSize: 11, color: "#555" }}>
          {s.model_id} · {s.turns_used} turns · {(s.last_prompt_tokens / 1000).toFixed(1)}K ctx
        </div>
        <div style={{ fontSize: 10, color: "#888", fontFamily: "monospace" }}>
          {s.working_dir}
        </div>
      </div>
      <button
        onClick={(e) => {
          e.stopPropagation();
          onClose();
        }}
        style={{ ...btnStyle, padding: "2px 6px", fontSize: 10, color: "#c00" }}
      >
        ×
      </button>
    </div>
  );
}