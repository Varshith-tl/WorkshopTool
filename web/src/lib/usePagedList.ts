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

function merge<T extends Row>(held: T[], arriving: T[], oldestFirst: boolean): T[] {
  const byId = new Map(held.map((row) => [row.id, row]));
  for (const row of arriving) byId.set(row.id, row);
  const order = oldestFirst ? (a: Row, b: Row) => -newestFirst(a, b) : newestFirst;
  return [...byId.values()].sort(order);
}

/**
 * `oldestFirst` is for queues rather than feeds. Questions are answered
 * first-asked-first, so the first page has to be the oldest rows and Load more
 * has to walk forward — which means the cursor comes off the END of what is
 * held, not the start, and the server compares the other way round.
 */
export function usePagedList<T extends Row>(
  path: string | null,
  { pageSize = PAGE_SIZE, oldestFirst = false }: { pageSize?: number; oldestFirst?: boolean } = {},
) {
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
        query.set(oldestFirst ? "after" : "before", cursor.created_at);
        query.set(oldestFirst ? "after_id" : "before_id", cursor.id);
      }
      return api.get<T[]>(`${path}?${query}`);
    },
    [path, pageSize, oldestFirst],
  );

  const reload = useCallback(async () => {
    try {
      const page = await fetchPage();
      // Reading a queue forward, page one is the OLDEST rows — so it never
      // contains the question just asked. Once the list is longer than a page,
      // the tail has to be fetched too or the room stops seeing new questions.
      // Page one is still worth re-reading: it carries status changes.
      const tail =
        oldestFirst && held.current.length >= pageSize && held.current.at(-1)
          ? await fetchPage(held.current.at(-1))
          : [];
      setItems((current) => merge(current, [...page, ...tail], oldestFirst));
      // Only the first load can tell us there is more; afterwards `hasMore`
      // belongs to the deepest page fetched, not to this one.
      setHasMore((current) => (held.current.length === 0 ? page.length === pageSize : current));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load that.");
    }
  }, [fetchPage, pageSize, oldestFirst]);

  const loadMore = useCallback(async () => {
    // The far end of what is held, whichever end that is. Reading a queue
    // forward, the cursor is the newest row; reading a feed back, the oldest.
    const edge = held.current.at(-1);
    if (!edge || loading) return;
    setLoading(true);
    try {
      const page = await fetchPage(edge);
      setItems((current) => merge(current, page, oldestFirst));
      setHasMore(page.length === pageSize);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load more.");
    } finally {
      setLoading(false);
    }
  }, [fetchPage, loading, pageSize, oldestFirst]);

  useEffect(() => {
    setItems([]);
    setHasMore(false);
    if (path) void reload();
    // Only when the list itself changes — reload is stable for a given path.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path]);

  return { items, hasMore, loading, error, reload, loadMore, setItems };
}
