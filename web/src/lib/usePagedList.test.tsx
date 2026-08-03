/**
 * A live list that pages.
 *
 * The behaviour worth protecting is the merge. These lists refresh on every
 * event in the room, and the obvious implementation — reload page one — throws
 * away everything the facilitator expanded. They press Load more, someone
 * votes, and the list collapses under them mid-session.
 */

import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PAGE_SIZE, usePagedList } from "./usePagedList";

type Row = { id: string; created_at: string; text: string };

/** Newest first, the way the server returns them. */
function rows(from: number, count: number): Row[] {
  return Array.from({ length: count }, (_, i) => {
    const n = from + i;
    return {
      id: `r${String(1000 - n).padStart(4, "0")}`,
      created_at: new Date(Date.UTC(2026, 7, 1, 12, 0, 0) - n * 1000).toISOString(),
      text: `row ${n}`,
    };
  });
}

function respondWith(pages: Row[][]) {
  let call = 0;
  vi.mocked(fetch).mockImplementation(() => {
    const body = pages[Math.min(call, pages.length - 1)];
    call += 1;
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ success: true, data: body, error: null }),
    } as Response);
  });
}

beforeEach(() => vi.stubGlobal("fetch", vi.fn()));
afterEach(() => vi.unstubAllGlobals());

describe("the first page", () => {
  it("loads on mount", async () => {
    respondWith([rows(0, 3)]);

    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));

    await waitFor(() => expect(result.current.items).toHaveLength(3));
  });

  it("asks for the page size and no cursor", async () => {
    respondWith([rows(0, 3)]);

    renderHook(() => usePagedList<Row>("/api/v1/things"));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    const url = String(vi.mocked(fetch).mock.calls[0][0]);
    expect(url).toContain(`limit=${PAGE_SIZE}`);
    expect(url).not.toContain("before");
  });

  it("offers more only when the page came back full", async () => {
    respondWith([rows(0, PAGE_SIZE)]);

    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));

    await waitFor(() => expect(result.current.hasMore).toBe(true));
  });

  it("does not offer more when it plainly is not", async () => {
    respondWith([rows(0, 3)]);

    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));

    await waitFor(() => expect(result.current.items).toHaveLength(3));
    expect(result.current.hasMore).toBe(false);
  });

  it("fetches nothing at all without a path", () => {
    respondWith([rows(0, 3)]);

    renderHook(() => usePagedList<Row>(null));

    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("loading more", () => {
  it("sends the oldest row it holds as the cursor", async () => {
    const first = rows(0, PAGE_SIZE);
    respondWith([first, rows(PAGE_SIZE, 5)]);
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    await act(() => result.current.loadMore());

    const url = String(vi.mocked(fetch).mock.calls[1][0]);
    const oldest = first[first.length - 1];
    expect(decodeURIComponent(url)).toContain(`before=${oldest.created_at}`);
    expect(url).toContain(`before_id=${oldest.id}`);
  });

  it("appends rather than replaces", async () => {
    respondWith([rows(0, PAGE_SIZE), rows(PAGE_SIZE, 5)]);
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.items).toHaveLength(PAGE_SIZE));

    await act(() => result.current.loadMore());

    expect(result.current.items).toHaveLength(PAGE_SIZE + 5);
  });

  it("stops offering more once a short page comes back", async () => {
    respondWith([rows(0, PAGE_SIZE), rows(PAGE_SIZE, 5)]);
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    await act(() => result.current.loadMore());

    expect(result.current.hasMore).toBe(false);
  });

  it("does nothing when there is nothing held to page from", async () => {
    respondWith([[]]);
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.items).toHaveLength(0));

    await act(() => result.current.loadMore());

    expect(fetch).toHaveBeenCalledTimes(1);
  });
});

describe("staying loaded while the room carries on", () => {
  it("keeps the expanded pages when an event refreshes the list", async () => {
    // The bug this hook exists to prevent.
    const first = rows(0, PAGE_SIZE);
    respondWith([first, rows(PAGE_SIZE, 20), first]);
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.items).toHaveLength(PAGE_SIZE));
    await act(() => result.current.loadMore());
    expect(result.current.items).toHaveLength(PAGE_SIZE + 20);

    await act(() => result.current.reload());

    expect(result.current.items).toHaveLength(PAGE_SIZE + 20);
  });

  it("puts a row that arrived during the session at the top", async () => {
    respondWith([rows(5, 3), [...rows(0, 1), ...rows(5, 3)]]);
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.items).toHaveLength(3));

    await act(() => result.current.reload());

    expect(result.current.items).toHaveLength(4);
    expect(result.current.items[0].text).toBe("row 0");
  });

  it("never shows the same row twice", async () => {
    const overlapping = rows(0, 4);
    respondWith([overlapping, overlapping]);
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.items).toHaveLength(4));

    await act(() => result.current.reload());

    expect(new Set(result.current.items.map((r) => r.id)).size).toBe(4);
  });

  it("takes the fresher copy of a row it already held", async () => {
    const before = rows(0, 1);
    const after = [{ ...before[0], text: "edited" }];
    respondWith([before, after]);
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.items).toHaveLength(1));

    await act(() => result.current.reload());

    expect(result.current.items[0].text).toBe("edited");
  });
});

describe("when it goes wrong", () => {
  it("says so rather than showing an empty list", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      status: 500,
      json: () =>
        Promise.resolve({ success: false, data: null, error: { code: "x", message: "Nope" } }),
    } as Response);

    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));

    await waitFor(() => expect(result.current.error).toMatch(/nope/i));
  });

  it("keeps what it already had when loading more fails", async () => {
    const first = rows(0, PAGE_SIZE);
    let call = 0;
    vi.mocked(fetch).mockImplementation(() => {
      call += 1;
      if (call === 1) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ success: true, data: first, error: null }),
        } as Response);
      }
      return Promise.resolve({
        ok: false,
        status: 500,
        json: () =>
          Promise.resolve({ success: false, data: null, error: { code: "x", message: "Nope" } }),
      } as Response);
    });
    const { result } = renderHook(() => usePagedList<Row>("/api/v1/things"));
    await waitFor(() => expect(result.current.items).toHaveLength(PAGE_SIZE));

    await act(() => result.current.loadMore());

    expect(result.current.items).toHaveLength(PAGE_SIZE);
    expect(result.current.error).toMatch(/nope/i);
  });
});
