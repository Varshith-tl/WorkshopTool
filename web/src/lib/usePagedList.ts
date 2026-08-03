"use client";

/**
 * A list that arrives a page at a time and keeps arriving.
 *
 * These lists are live: the run console refreshes on every event in the room.
 * A naive reload would fetch page one and throw away everything the facilitator
 * had expanded — they press Load more, someone votes, and the list collapses
 * under them.
 *
 * So a reload fetches only the newest page and MERGES. Rows already held stay
 * held, rows that changed are replaced, rows that are new go to the top. The
 * order is then the server's own: newest first, ties broken by id, which is
 * what the cursor depends on.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "@/lib/api";

/** Matches DEFAULT_LIMIT in api/app/paging.py. */
export const PAGE_SIZE = 50;

type Row = { id: string; created_at: string };

function newestFirst(a: Row, b: Row) {
  if (a.created_at !== b.created_at) return a.created_at < b.created_at ? 1 : -1;
  return a.id < b.id ? 1 : -1;
}

function merge<T extends Row>(held: T[], arriving: T[]): T[] {
  const byId = new Map(held.map((row) => [row.id, row]));
  for (const row of arriving) byId.set(row.id, row);
  return [...byId.values()].sort(newestFirst);
}

export function usePagedList<T extends Row>(path: string | null, pageSize = PAGE_SIZE) {
  const [items, setItems] = useState<T[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Reload is called from an event handler that must not re-subscribe every
  // time the list changes, so the current items are read from a ref.
  const held = useRef<T[]>([]);
  held.current = items;

  const fetchPage = useCallback(
    async (cursor?: Row) => {
      if (!path) return [];
      const query = new URLSearchParams({ limit: String(pageSize) });
      if (cursor) {
        query.set("before", cursor.created_at);
        query.set("before_id", cursor.id);
      }
      return api.get<T[]>(`${path}?${query}`);
    },
    [path, pageSize],
  );

  const reload = useCallback(async () => {
    try {
      const page = await fetchPage();
      setItems((current) => merge(current, page));
      // Only the first load can tell us there is more; afterwards `hasMore`
      // belongs to the deepest page fetched, not to this one.
      setHasMore((current) => (held.current.length === 0 ? page.length === pageSize : current));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load that.");
    }
  }, [fetchPage, pageSize]);

  const loadMore = useCallback(async () => {
    const oldest = held.current.at(-1);
    if (!oldest || loading) return;
    setLoading(true);
    try {
      const page = await fetchPage(oldest);
      setItems((current) => merge(current, page));
      setHasMore(page.length === pageSize);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load more.");
    } finally {
      setLoading(false);
    }
  }, [fetchPage, loading, pageSize]);

  useEffect(() => {
    setItems([]);
    setHasMore(false);
    if (path) void reload();
    // Only when the list itself changes — reload is stable for a given path.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path]);

  return { items, hasMore, loading, error, reload, loadMore, setItems };
}
