import { request } from "./http";
import type { ChangesResponse, FileMutationResponse } from "./openapi";

type Changes = ChangesResponse;
type FileMutation = FileMutationResponse;

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000/api/v1";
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
        `${API_BASE}/projects/upload`,
        {
            method: "POST",
            body: formData,
        }
    );

    return handleResponse(response) as Promise<Project>;
}

export async function importGitRepository(url: string) {
    const response = await fetch(
        `${API_BASE}/projects/git`,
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
    const response = await fetch(`${API_BASE}/projects`);

    return handleResponse(response) as Promise<Project[]>;
}

export async function getProjectFiles(id: string) {
    const response = await fetch(
        `${API_BASE}/projects/${id}/files`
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
    const response = await fetch(`${API_BASE}/projects/${id}/tree`, { cache: "no-store" });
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
            const response = await fetch(`${API_BASE}/jobs/${jobId}`, { cache: "no-store" });
            const job = await handleResponse(response) as Job;
            const done = inspect(job);
            if (done) return done;
            await new Promise((resolve) => window.setTimeout(resolve, 500));
        }
    };
    if (!("EventSource" in window)) return poll();
    return new Promise<Job>((resolve, reject) => {
        const source = new EventSource(`${API_BASE}/jobs/${jobId}/events`);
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
    const response = await fetch(`${API_BASE}/projects/${id}`);
    return handleResponse(response);
}

export async function indexProject(id: string, onProgress?: (job: Job) => void) {
    const response = await fetch(
        `${API_BASE}/projects/${id}/index`,
        { method: "POST" }
    );

    const accepted = await handleResponse(response) as JobAccepted;
    return waitForJob(accepted.job_id, onProgress);
}

export async function getIndexStatus(id: string) {
    const response = await fetch(
        `${API_BASE}/projects/${id}/index`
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
        `${API_BASE}/projects/${id}/symbols?${params.toString()}`
    );

    return handleResponse(response);
}

export async function getFileContent(
    id: string,
    path: string
): Promise<{ path: string; content: string; line_count: number }> {

    const params = new URLSearchParams({ path });

    const response = await fetch(
        `${API_BASE}/projects/${id}/file?${params.toString()}`,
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
  const response = await fetch(`${API_BASE}/projects/${id}/analyze-diff`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ diff, max_depth: maxDepth }),
  });
  return handleResponse(response);
}

export async function buildGraph(id: string, onProgress?: (job: Job) => void) {
  const response = await fetch(`${API_BASE}/projects/${id}/graph`, {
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
  const response = await fetch(`${API_BASE}/projects/${id}/graph`);
  return handleResponse(response);
}

export async function analyzeSymbolImpact(
  id: string,
  symbolId: string,
  maxDepth: number = 3
): Promise<SymbolImpactResult> {
  const params = new URLSearchParams({ symbol_id: symbolId, max_depth: String(maxDepth) });
  const response = await fetch(
    `${API_BASE}/projects/${id}/impact-neighborhood?${params.toString()}`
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

export async function resetBaseline(id: string): Promise<{ status: string }> {
  return request(`/projects/${encodeURIComponent(id)}/baseline/reset`, { method: "POST" });
}
