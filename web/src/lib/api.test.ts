/**
 * The API client unwraps the { success, data, error } envelope exactly once, so
 * every caller can treat a resolved promise as data and a rejection as an error.
 * If that contract slips, failures start rendering as content.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "./api";

function respond(body: unknown, status = 200) {
  return Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  } as Response);
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("unwrapping", () => {
  it("returns data on success", async () => {
    vi.mocked(fetch).mockReturnValue(
      respond({ success: true, data: { id: "1" }, error: null }),
    );

    await expect(api.get("/x")).resolves.toEqual({ id: "1" });
  });

  it("throws ApiError carrying the code and status", async () => {
    vi.mocked(fetch).mockReturnValue(
      respond({ success: false, data: null, error: { code: "not_found", message: "Nope" } }, 404),
    );

    await expect(api.get("/x")).rejects.toMatchObject({
      name: "ApiError",
      code: "not_found",
      message: "Nope",
      status: 404,
    });
  });

  it("throws when the body says failure even on a 200", async () => {
    // Defensive: a 200 with success:false is a server bug, but treating it as
    // data would render an error object as content.
    vi.mocked(fetch).mockReturnValue(
      respond({ success: false, data: null, error: { code: "weird", message: "Odd" } }, 200),
    );

    await expect(api.get("/x")).rejects.toBeInstanceOf(ApiError);
  });

  it("turns an unreadable body into a network_error rather than crashing", async () => {
    vi.mocked(fetch).mockReturnValue(
      Promise.resolve({
        ok: false,
        status: 502,
        json: () => Promise.reject(new Error("not json")),
      } as unknown as Response),
    );

    await expect(api.get("/x")).rejects.toMatchObject({ code: "network_error", status: 502 });
  });
});

describe("requests", () => {
  it("sends credentials so the __Host- participant cookie travels", async () => {
    vi.mocked(fetch).mockReturnValue(respond({ success: true, data: null, error: null }));

    await api.get("/x");

    expect(vi.mocked(fetch).mock.calls[0][1]).toMatchObject({ credentials: "include" });
  });

  it("serialises a POST body as JSON", async () => {
    vi.mocked(fetch).mockReturnValue(respond({ success: true, data: null, error: null }));

    await api.post("/x", { a: 1 });

    const init = vi.mocked(fetch).mock.calls[0][1]!;
    expect(init.method).toBe("POST");
    expect(init.body).toBe('{"a":1}');
  });

  it("omits the body when there is no payload", async () => {
    vi.mocked(fetch).mockReturnValue(respond({ success: true, data: null, error: null }));

    await api.post("/x");

    expect(vi.mocked(fetch).mock.calls[0][1]!.body).toBeUndefined();
  });

  it("uses PUT for api.put", async () => {
    vi.mocked(fetch).mockReturnValue(respond({ success: true, data: null, error: null }));

    await api.put("/x", { value: "v" });

    expect(vi.mocked(fetch).mock.calls[0][1]!.method).toBe("PUT");
  });
});
