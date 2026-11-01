const API_BASE = "http://localhost:8000/api/v1";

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

export async function getProject(id: string): Promise<Project> {
    const response = await fetch(`${API_BASE}/projects/${id}`);
    return handleResponse(response);
}

export async function indexProject(id: string) {
    const response = await fetch(
        `${API_BASE}/projects/${id}/index`,
        { method: "POST" }
    );

    return handleResponse(response);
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
) {

    const params = new URLSearchParams({ path });

    const response = await fetch(
        `${API_BASE}/projects/${id}/file?${params.toString()}`
    );

    return handleResponse(response);
}