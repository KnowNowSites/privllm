export interface ModelInfo {
  id: string;
  size_bytes: number;
  audit_status: "pass" | "warn" | "fail" | "un_audited";
  audit_sha256: string | null;
  audit_findings_count: number;
  is_split?: boolean;
  parts_count?: number;
}

export interface ServerInfo {
  id: string;
  model_id: string;
  port: number;
  status: string;
  uptime_seconds: number;
  pid: number | null;
  log_path: string;
  job_active_processes?: number;
  containment_at_spawn?: { active: boolean; rule_name_sha: string };
}

export interface HealthInfo {
  status: string;
  service: string;
  version: string;
  running_servers: number;
  auditor: string;
  allow_warn: boolean;
  containment: {
    name: string;
    active: boolean;
    rule_present: boolean;
    rule_correct: boolean;
    elevated: boolean;
  };
  startup_orphans: {
    found: number;
    killed: number;
    kept: number;
    errors: string[];
  };
}

export interface ChatMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

export interface AuditFinding {
  severity: "info" | "warn" | "fail";
  code: string;
  message: string;
  details: Record<string, any>;
}

export interface AuditReport {
  model_id: string;
  model_path: string;
  sha256: string;
  size_bytes: number;
  audited_at: number;
  auditor: string;
  status: "pass" | "warn" | "fail" | "un_audited";
  findings: AuditFinding[];
}

export interface InferenceSettings {
  threads: number;
  ctx: number;
  maxTokens: number;
  temperature: number;
}

export interface StoredSession {
  model_id: string | null;
  messages: ChatMessage[];
}

export interface DownloadTask {
  id: string;
  url: string;
  filename: string;
  status: "pending" | "downloading" | "completed" | "error";
  downloaded_bytes: number;
  total_bytes: number;
  error: string | null;
  started_at: number;
}

export interface ConversationInfo {
  id: string;
  title: string;
  model_id: string | null;
  created_at: number;
  updated_at: number;
  message_count: number;
}

export interface ConversationDetail extends ConversationInfo {
  messages: {
    id: number;
    role: "user" | "assistant" | "system";
    content: string;
    created_at: number;
  }[];
}

export interface BenchmarkMetric {
  value: number | string;
  verdict: "PASS" | "WARN" | "FAIL";
}

export interface BenchmarkResult {
  id?: number;
  model_id: string;
  sha256: string | null;
  timestamp: number;
  load_time_s: number | null;
  ttft_s: number | null;
  gen_speed_tps: number | null;
  peak_ram_mb: number | null;
  stability: string;
  verdict: "PASS" | "WARN" | "FAIL";
  details: {
    metrics: Record<string, BenchmarkMetric>;
    prompt: string;
    max_tokens: number;
    ctx: number;
  };
  error?: string | null;
}

export interface BenchmarkTask {
  task_id: string;
  model_id: string;
  status: "queued" | "running" | "completed" | "error";
  progress: string;
  started_at: number;
  finished_at: number | null;
  result: BenchmarkResult | null;
  error: string | null;
}

export interface QualityProblemResult {
  task_id?: string;      // for coding
  index?: number;        // for reasoning
  passed?: boolean;      // coding
  correct?: boolean;     // reasoning
  expected?: string;     // reasoning
  got?: string | null;   // reasoning
  error?: string;        // coding failures
}

export interface QualitySectionResult {
  passed?: number;       // coding
  correct?: number;      // reasoning
  total: number;
  score: number;         // 0.0 - 1.0
  problems: QualityProblemResult[];
}

export interface QualityResult {
  id?: number;
  model_id: string;
  sha256: string | null;
  timestamp: number;
  coding_score: number | null;
  reasoning_score: number | null;
  overall_score: number | null;
  details: {
    coding: QualitySectionResult | null;
    reasoning: QualitySectionResult | null;
  };
}

export interface HfFilePart {
  filename: string;
  size: number;
  part_num: number;
}

export interface HfFileGroup {
  id: string;
  quantization: string | null;
  is_split: boolean;
  is_mmproj: boolean;
  expected_parts: number;
  parts: HfFilePart[];
  total_size: number;
  complete: boolean;
}

export interface HarnessSessionInfo {
  session_id: string;
  model_id: string;
  working_dir: string;
  created_at: number;
  updated_at?: number;
  turns_used: number;
  last_prompt_tokens: number;
}

export interface HarnessSessionStatus extends HarnessSessionInfo {
  messages_count: number;
  read_paths: string[];
}

export interface HarnessToolCall {
  name: string;
  args: Record<string, any>;
  result_preview: string;
}

export interface HarnessDisplayMessage {
  role: "user" | "assistant";
  content: string;
  tool_calls?: HarnessToolCall[];
}

export interface HarnessTurnResponse {
  response?: string;
  error?: string;
  tool_calls: HarnessToolCall[];
  turns?: number;
  duration_s?: number;
  total_prompt_tokens?: number;
  last_prompt_tokens?: number;
  context_tokens?: number;
  context_limit?: number;
  requires_compact?: boolean;
}