export const SERVER_URL_STORAGE_KEY = "ripplegraph_server_url";

export function getApiBase(): string {
  if (typeof window !== "undefined") {
    const saved = window.localStorage.getItem(SERVER_URL_STORAGE_KEY)?.trim();
    if (saved) {
      return saved.endsWith("/api/v1") ? saved : `${saved.replace(/\/+$/, "")}/api/v1`;
    }
  }
  return import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8000/api/v1";
}

export class ApiError extends Error {
  readonly status: number;
  readonly detail?: unknown;
  constructor(status: number, message: string, detail?: unknown) { super(message); this.name = "ApiError"; this.status = status; this.detail = detail; }
}

/** Centralises response parsing so callers get typed errors and can cancel requests. */
export async function request<T>(path: string, init: RequestInit = {}, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${getApiBase()}${path}`, { ...init, signal });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof payload === "object" && payload !== null && "detail" in payload ? payload.detail : payload;
    throw new ApiError(response.status, typeof detail === "string" ? detail : `Request failed (${response.status})`, detail);
  }
  return payload as T;
}
