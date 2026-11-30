const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly detail?: unknown;
  constructor(status: number, message: string, detail?: unknown) { super(message); this.name = "ApiError"; this.status = status; this.detail = detail; }
}

/** Centralises response parsing so callers get typed errors and can cancel requests. */
export async function request<T>(path: string, init: RequestInit = {}, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { ...init, signal });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof payload === "object" && payload !== null && "detail" in payload ? payload.detail : payload;
    throw new ApiError(response.status, typeof detail === "string" ? detail : `Request failed (${response.status})`, detail);
  }
  return payload as T;
}
