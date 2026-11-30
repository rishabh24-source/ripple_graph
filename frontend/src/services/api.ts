import { getApiBase, request } from "./http";
import type { ChangesResponse, FileMutationResponse } from "./openapi";

type Changes = ChangesResponse;
type FileMutation = FileMutationResponse;

export { ApiError } from "./http";

export interface Project {
    id: string;
    name: string;
    source: string;
    language: string;
    project_type: string;
    status: string;
    indexing_status: string;
    created_at: string;
    statistics: {
        total_files: number;
        python_files_count: number;
        total_size_bytes: number;
        python_files: Array<{
            path: string;
            name: string;
            size: number;
        }>;
    };
}

async function handleResponse(response: Response) {
    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.detail || "Something went wrong");
    }

    return data;
}

export async function uploadProject(file: File) {
    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(
        `${getApiBase()}/projects/upload`,
        {
            method: "POST",
            body: formData,
        }
    );

    return handleResponse(response) as Promise<Project>;
}

export async function importGitRepository(url: string) {
    const response = await fetch(
        `${getApiBase()}/projects/git`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                repository_url: url,
            }),
        }
    );

    return handleResponse(response) as Promise<Project>;
}

export async function getProjects() {
    const response = await fetch(`${getApiBase()}/projects`);

    return handleResponse(response) as Promise<Project[]>;
}

export async function getProjectFiles(id: string) {
    const response = await fetch(
        `${getApiBase()}/projects/${id}/files`
    );

    return handleResponse(response);
}

export interface ProjectFile {
    path: string;
    name: string;
    size: number;
}

interface TreeFile extends ProjectFile {
    type: "file";
    language: string;
    size: number;
    git_status: "M" | "A" | null;
}

interface DeletedTreeFile extends Omit<TreeFile, "size" | "git_status"> {
    size: null;
    git_status: "D";
}

export type ProjectTreeFile = TreeFile | DeletedTreeFile;

export type ProjectTreeNode = ProjectTreeFile | {
    type: "directory";
    path: string;
    name: string;
    children: ProjectTreeNode[];
};

export async function getProjectTree(id: string): Promise<{
    project_id: string;
    tree: ProjectTreeNode[];
}> {
    const response = await fetch(`${getApiBase()}/projects/${id}/tree`, { cache: "no-store" });
    return handleResponse(response);
}

export interface Symbol {
    symbol_id: string;
    name: string;
    qualified_name: string;
    type: string;
    file: string;
    start_line: number;
    end_line: number;
    parameters?: string;
    return_annotation?: string | null;
    docstring?: string | null;
}

export interface IndexSummary {
    total_files: number;
    python_files: number;
    indexed_files: number;
    failed_files: number;
    total_symbols: number;
    total_imports: number;
    total_calls: number;
}

export interface Job {
    id: string;
    project_id: string;
    kind: string;
    status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
    progress: number;
    message: string | null;
    result_ref: Record<string, unknown> | null;
    error: { message?: string } | null;
}

interface JobAccepted { job_id: string; status_url: string }

export async function waitForJob(
    jobId: string,
    onProgress?: (job: Job) => void
): Promise<Job> {
    const terminal = new Set(["succeeded", "failed", "cancelled"]);
    const inspect = (job: Job): Job | null => {
        onProgress?.(job);
        if (!terminal.has(job.status)) return null;
        if (job.status !== "succeeded") {
            throw new Error(job.error?.message || job.message || `Job ${job.status}`);
        }
        return job;
    };
    const poll = async (): Promise<Job> => {
        while (true) {
            const response = await fetch(`${getApiBase()}/jobs/${jobId}`, { cache: "no-store" });
            const job = await handleResponse(response) as Job;
            const done = inspect(job);
            if (done) return done;
            await new Promise((resolve) => window.setTimeout(resolve, 500));
        }
    };
    if (!("EventSource" in window)) return poll();
    return new Promise<Job>((resolve, reject) => {
        const source = new EventSource(`${getApiBase()}/jobs/${jobId}/events`);
        source.addEventListener("progress", (event) => {
            try {
                const done = inspect(JSON.parse((event as MessageEvent).data) as Job);
                if (done) { source.close(); resolve(done); }
            } catch (error) { source.close(); reject(error); }
        });
        source.onerror = () => {
            source.close();
            poll().then(resolve, reject);
        };
    });
}

export async function getProject(id: string): Promise<Project> {
    const response = await fetch(`${getApiBase()}/projects/${id}`);
    return handleResponse(response);
}

export async function indexProject(id: string, onProgress?: (job: Job) => void) {
    const response = await fetch(
        `${getApiBase()}/projects/${id}/index`,
        { method: "POST" }
    );

    const accepted = await handleResponse(response) as JobAccepted;
    return waitForJob(accepted.job_id, onProgress);
}

export async function getIndexStatus(id: string) {
    const response = await fetch(
        `${getApiBase()}/projects/${id}/index`
    );

    return handleResponse(response);
}

export async function getProjectSymbols(
    id: string,
    file?: string
): Promise<{ total: number; symbols: Symbol[] }> {

    const params = new URLSearchParams();

    if (file) {
        params.set("file", file);
    }

    const response = await fetch(
        `${getApiBase()}/projects/${id}/symbols?${params.toString()}`
    );

    return handleResponse(response);
}

export async function getFileContent(
    id: string,
    path: string
): Promise<{ path: string; content: string; line_count: number }> {

    const params = new URLSearchParams({ path });

    const response = await fetch(
        `${getApiBase()}/projects/${id}/file?${params.toString()}`,
        { cache: "no-store" }
    );

    return handleResponse(response);
}
export interface ImpactEntry {
  node_id: string;
  node_type: string;
  name: string;
  qualified_name: string;
  symbol_id: string;
  file: string;
  line_start: number;
  line_end: number;
  hop_distance: number;
  impact_type: "direct" | "transitive";
  evidence: Array<{ file: string; line: number; expression: string }>;
  affected_by: string[];
}

export interface ChangedSymbol {
  symbol_id: string;
  name: string;
  qualified_name: string;
  type: string;
  file: string;
  start_line: number;
  end_line: number;
  changed_lines: number[];
  change_types: string[];
}

export interface DiffAnalysisResult {
  project_id: string;
  status: string;
  change_summary: {
    files_changed: number;
    added_lines: number;
    deleted_lines: number;
    changed_symbols: number;
    unmapped_changes: number;
  };
  changed_files: string[];
  changed_symbols: ChangedSymbol[];
  impact_summary: {
    max_depth: number;
    affected_entities: number;
    direct_dependencies: number;
    transitive_dependencies: number;
    affected_files: number;
  };
  risk: {
    score: number;
    level: "none" | "low" | "medium" | "high" | "critical";
    merge_decision: "go" | "review" | "no-go";
    affected_tests: string[];
  };
  affected_files: string[];
  impacts: ImpactEntry[];
  unmapped_changes: Array<{ file: string; line: number; change_type: string; reason: string }>;
}

export interface SymbolImpactResult {
  project_id: string;
  status: string;
  changed_symbol: {
    symbol_id: string;
    name: string;
    qualified_name: string;
    file: string;
    line_start: number;
    line_end: number;
  };
  analysis: {
    max_depth: number;
    affected_entities: number;
    direct_dependencies: number;
    transitive_dependencies: number;
    affected_files: number;
  };
  affected_files: string[];
  impacts: ImpactEntry[];
}

export async function analyzeDiff(
  id: string,
  diff: string,
  maxDepth: number = 3
): Promise<DiffAnalysisResult> {
  const response = await fetch(`${getApiBase()}/projects/${id}/analyze-diff`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ diff, max_depth: maxDepth }),
  });
  return handleResponse(response);
}

export async function buildGraph(id: string, onProgress?: (job: Job) => void) {
  const response = await fetch(`${getApiBase()}/projects/${id}/graph`, {
    method: "POST",
  });
  const accepted = await handleResponse(response) as JobAccepted;
  return waitForJob(accepted.job_id, onProgress);
}

// ─── Graph Visualization Types ──────────────────────────────────────────────

export interface GraphNode {
  id: string;
  node_type: "file" | "module" | "symbol";
  label: string;
  file?: string;
  module?: string;
  // symbol-specific
  symbol_id?: string;
  name?: string;
  qualified_name?: string;
  symbol_type?: string;
  line_start?: number;
  line_end?: number;
  parameters?: string | null;
  return_annotation?: string | null;
  docstring?: string | null;
  decorators?: string[];
  bases?: string[];
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: "CALLS" | "IMPORTS" | "CONTAINS_SYMBOL" | "CONTAINS_FILE";
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  summary: { nodes: number; edges: number };
}

export async function getGraphData(id: string): Promise<GraphData> {
  const response = await fetch(`${getApiBase()}/projects/${id}/graph`);
  return handleResponse(response);
}

export async function analyzeSymbolImpact(
  id: string,
  symbolId: string,
  maxDepth: number = 3
): Promise<SymbolImpactResult> {
  const params = new URLSearchParams({ symbol_id: symbolId, max_depth: String(maxDepth) });
  const response = await fetch(
    `${getApiBase()}/projects/${id}/impact-neighborhood?${params.toString()}`
  );
  return handleResponse(response);
}

export type { Changes, FileMutation };

export async function saveFile(id: string, path: string, content: string, baseSha256: string | null, signal?: AbortSignal): Promise<FileMutation> {
  return request(`/projects/${encodeURIComponent(id)}/file?path=${encodeURIComponent(path)}`, {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content, base_sha256: baseSha256 }),
  }, signal);
}

export async function deleteProjectFile(id: string, path: string): Promise<FileMutation> {
  return request(`/projects/${encodeURIComponent(id)}/file?path=${encodeURIComponent(path)}`, { method: "DELETE" });
}

export async function revertProjectFile(id: string, path: string): Promise<FileMutation> {
  return request(`/projects/${encodeURIComponent(id)}/file/revert?path=${encodeURIComponent(path)}`, { method: "POST" });
}

export async function getChanges(id: string, signal?: AbortSignal): Promise<Changes> {
  return request(`/projects/${encodeURIComponent(id)}/changes`, { cache: "no-store" }, signal);
}

export async function getWorkingDiff(id: string, signal?: AbortSignal): Promise<{ diff: string; has_changes: boolean }> {
  return request(`/projects/${encodeURIComponent(id)}/diff`, { cache: "no-store" }, signal);
}

export async function resetBaseline(id: string): Promise<{ status: string }> {
  return request(`/projects/${encodeURIComponent(id)}/baseline/reset`, { method: "POST" });
}

export interface AlertDispatchPayload {
  analysis_result: Record<string, unknown>;
  slack_webhook_url?: string;
  discord_webhook_url?: string;
  email_recipients?: string[];
  generic_webhook_url?: string;
  github_repo?: string;
  github_pr?: number;
}

export interface AlertDispatchResponse {
  project_id: string;
  project_name: string;
  dispatched_channels: Record<string, { status: string; channel?: string; error?: string; status_code?: number }>;
}

export async function dispatchProjectAlert(
  projectId: string,
  payload: AlertDispatchPayload
): Promise<AlertDispatchResponse> {
  const response = await fetch(`${getApiBase()}/projects/${projectId}/alerts/dispatch`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse(response);
}

export async function getConfiguredNotificationChannels(): Promise<{
  slack_configured: boolean;
  discord_configured: boolean;
  email_configured: boolean;
  webhook_configured: boolean;
  github_configured: boolean;
}> {
  const response = await fetch(`${getApiBase()}/notifications/channels`);
  return handleResponse(response);
}

export interface HiddenDependency {
  symbol_id?: string | null;
  name?: string | null;
  file?: string | null;
  similarity?: number;
  reason: string;
}

export interface AiBriefingResponse {
  provider: "gemini" | "fallback";
  summary: string;
  key_risks: string[];
  review_checklist: string[];
  recommendation: string;
  hidden_dependencies: HiddenDependency[];
}

export interface SuggestFixResponse {
  provider: "gemini" | "fallback";
  caller_name: string;
  caller_file: string;
  needs_change: boolean;
  reason: string;
  suggested_code: string;
  original_snippet: string;
}

export interface GenerateTestsResponse {
  provider: "gemini" | "fallback";
  test_code: string;
  test_names: string[];
  explanation: string;
}

export async function fetchAiBriefing(
  projectId: string,
  diff: string,
  analysisResult: DiffAnalysisResult
): Promise<AiBriefingResponse> {
  const response = await fetch(`${getApiBase()}/projects/${projectId}/ai/briefing`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ diff, analysis_result: analysisResult }),
  });
  return handleResponse(response);
}

export async function fetchCallerFix(
  projectId: string,
  payload: {
    diff: string;
    caller_name: string;
    caller_file: string;
    line_start: number;
    line_end: number;
  }
): Promise<SuggestFixResponse> {
  const response = await fetch(`${getApiBase()}/projects/${projectId}/ai/suggest-fix`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse(response);
}

export async function fetchGeneratedTests(
  projectId: string,
  diff: string,
  analysisResult: DiffAnalysisResult
): Promise<GenerateTestsResponse> {
  const response = await fetch(`${getApiBase()}/projects/${projectId}/ai/generate-tests`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ diff, analysis_result: analysisResult }),
  });
  return handleResponse(response);
}

export interface TestRunCaseResult {
  requested_name: string;
  node_id: string;
  name: string;
  file: string;
  status: "passed" | "failed" | "error" | "skipped";
  duration_seconds: number;
  message: string;
}

export interface TestRunResult {
  project_id: string;
  status: "passed" | "failed" | "timeout";
  exit_code: number;
  duration_seconds: number;
  summary: {
    total: number;
    passed: number;
    failed: number;
    error: number;
    skipped: number;
  };
  tests: TestRunCaseResult[];
  output: string;
}

export async function runImpactedTests(
  projectId: string,
  tests: string[],
  onProgress?: (job: Job) => void
): Promise<TestRunResult> {
  const response = await fetch(`${getApiBase()}/projects/${encodeURIComponent(projectId)}/tests/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tests }),
  });
  const accepted = (await handleResponse(response)) as JobAccepted;
  const completed = await waitForJob(accepted.job_id, onProgress);
  if (!completed.result_ref) {
    throw new Error("Test run completed without results");
  }
  return completed.result_ref as unknown as TestRunResult;
}

export interface WatchdogCheck {
  name: string;
  status: "healthy" | "degraded" | "critical";
  detail: string;
  counts?: Record<string, number>;
}

export interface WatchdogStatus {
  service: string;
  status: "healthy" | "degraded" | "critical";
  checked_at: string;
  checks: WatchdogCheck[];
  alerts: string[];
  telemetry: {
    counters: Record<string, number>;
    histograms: Record<string, { count: number; total_seconds?: number; max_seconds?: number }>;
    recent_spans: Array<{ name: string; duration_ms: number; status: string; timestamp?: string }>;
  };
}

export async function getWatchdogStatus(): Promise<WatchdogStatus> {
  return request("/watchdog/status", { cache: "no-store" });
}

export async function triggerWatchdogCheck(): Promise<WatchdogStatus> {
  return request("/watchdog/check", { method: "POST" });
}

export interface ApprovalRecord {
  id: string;
  project_id: string;
  project_name: string;
  requester_name: string;
  manager_name: string;
  manager_email?: string | null;
  summary: string;
  risk_score: number;
  risk_level: string;
  affected_files: string[];
  affected_tests: string[];
  status: "pending" | "approved" | "rejected";
  created_at: string;
  decided_at?: string | null;
  reviewer_note: string;
  notification_dispatch?: Record<string, { status: string; error?: string }>;
}

export async function getProjectApprovals(projectId: string): Promise<{ project_id: string; approvals: ApprovalRecord[] }> {
  return request(`/projects/${encodeURIComponent(projectId)}/approvals`, { cache: "no-store" });
}

export async function submitApprovalRequest(
  projectId: string,
  payload: {
    requester_name: string;
    manager_name: string;
    manager_email?: string;
    summary: string;
    risk_score: number;
    risk_level: string;
    affected_files: string[];
    affected_tests: string[];
  }
): Promise<ApprovalRecord> {
  return request(`/projects/${encodeURIComponent(projectId)}/approvals`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function decideApproval(
  projectId: string,
  approvalId: string,
  decision: "approved" | "rejected",
  reviewerNote: string = ""
): Promise<ApprovalRecord> {
  return request(`/projects/${encodeURIComponent(projectId)}/approvals/${encodeURIComponent(approvalId)}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision, reviewer_note: reviewerNote }),
  });
}
