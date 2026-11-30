import { describe, expect, it, vi } from "vitest";
import { ApiError, request } from "./http";

describe("request", () => {
  it("exposes structured API errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Nope" }), { status: 409 })));
    await expect(request("/test")).rejects.toEqual(expect.objectContaining<ApiError>({ name: "ApiError", status: 409, message: "Nope" }));
  });
  it("forwards an abort signal", async () => {
    const signal = new AbortController().signal;
    const fetchMock = vi.fn().mockRejectedValue(new DOMException("aborted", "AbortError")); vi.stubGlobal("fetch", fetchMock);
    await expect(request("/test", {}, signal)).rejects.toThrow("aborted");
    expect(fetchMock).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ signal }));
  });
});
