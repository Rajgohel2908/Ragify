"use client";

import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import { api, IndexRunItem } from "@/lib/api";
import { usePopup } from "@/components/PopupProvider";

export interface TrackedIndexRun {
  id: number;
  sourceId: number;
  sourceName: string;
  status: string;
  chunkCount: number;
}

interface IndexingContextValue {
  trackedRuns: TrackedIndexRun[];
  activeSourceIds: number[];
  isBatchActive: boolean;
  trackRuns: (runs: Array<{ id: number; sourceId: number; sourceName: string; chunkCount?: number; status?: string }>) => void;
  subscribeRunComplete: (cb: () => void) => () => void;
}

const STORAGE_KEY = "ragify_active_index_runs";

const IndexingContext = createContext<IndexingContextValue>({
  trackedRuns: [],
  activeSourceIds: [],
  isBatchActive: false,
  trackRuns: () => {},
  subscribeRunComplete: () => () => {},
});

export function useIndexing() {
  return useContext(IndexingContext);
}

function readStoredRuns(): TrackedIndexRun[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeStoredRuns(runs: TrackedIndexRun[]): void {
  if (typeof window === "undefined") return;
  try {
    if (runs.length === 0) {
      window.sessionStorage.removeItem(STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(runs));
    }
  } catch {
    // ignore storage quota errors
  }
}

export function IndexingProvider({ children }: { children: React.ReactNode }) {
  const { notify } = usePopup();
  const [trackedRuns, setTrackedRuns] = useState<TrackedIndexRun[]>([]);
  const trackedRunsRef = useRef<TrackedIndexRun[]>([]);
  const notifiedRunIdsRef = useRef<Set<number>>(new Set());
  const listenersRef = useRef<Set<() => void>>(new Set());
  const transientErrorsRef = useRef<Map<number, number>>(new Map());
  const hydratedRef = useRef(false);

  const commitTrackedRuns = useCallback((nextRuns: TrackedIndexRun[]) => {
    trackedRunsRef.current = nextRuns;
    writeStoredRuns(nextRuns);
    setTrackedRuns(nextRuns);
  }, []);

  const emitRunComplete = useCallback(() => {
    listenersRef.current.forEach((cb) => {
      try {
        cb();
      } catch {
        // ignore subscriber errors
      }
    });
  }, []);

  const subscribeRunComplete = useCallback((cb: () => void) => {
    listenersRef.current.add(cb);
    return () => {
      listenersRef.current.delete(cb);
    };
  }, []);

  const notifyOnce = useCallback(
    (runId: number, message: string, variant: "success" | "error", durationMs: number) => {
      if (notifiedRunIdsRef.current.has(runId)) return false;
      notifiedRunIdsRef.current.add(runId);
      notify(message, variant, durationMs);
      return true;
    },
    [notify]
  );

  const trackRuns = useCallback(
    (runs: Array<{ id: number; sourceId: number; sourceName: string; chunkCount?: number; status?: string }>) => {
      if (!runs.length) return;
      const next = new Map<number, TrackedIndexRun>();
      for (const r of trackedRunsRef.current) next.set(r.id, r);

      let anyFinished = false;
      for (const r of runs) {
        if (r.status === "completed") {
          notifyOnce(
            r.id,
            `Indexing completed: "${r.sourceName}" (${r.chunkCount ?? 0} chunks).`,
            "success",
            3500
          );
          next.delete(r.id);
          anyFinished = true;
          continue;
        }
        if (r.status === "failed") {
          notifyOnce(r.id, `Indexing failed for "${r.sourceName}".`, "error", 4000);
          next.delete(r.id);
          anyFinished = true;
          continue;
        }
        notifiedRunIdsRef.current.delete(r.id);
        next.set(r.id, {
          id: r.id,
          sourceId: r.sourceId,
          sourceName: r.sourceName,
          status: r.status || "running",
          chunkCount: r.chunkCount ?? 0,
        });
      }
      commitTrackedRuns(Array.from(next.values()));
      if (anyFinished) {
        emitRunComplete();
      }
    },
    [commitTrackedRuns, notifyOnce, emitRunComplete]
  );

  // Hydrate active runs on mount (across reloads or navigating directly into any console route)
  useEffect(() => {
    if (hydratedRef.current) return;
    hydratedRef.current = true;
    const stored = readStoredRuns();
    if (stored.length > 0) {
      commitTrackedRuns(stored);
    }
    api
      .getActiveIndexRuns("running")
      .then((serverRuns: IndexRunItem[]) => {
        if (!Array.isArray(serverRuns) || serverRuns.length === 0) return;
        const next = new Map<number, TrackedIndexRun>();
        for (const r of trackedRunsRef.current) next.set(r.id, r);
        for (const sr of serverRuns) {
          next.set(sr.id, {
            id: sr.id,
            sourceId: Number(sr.source_id || 0),
            sourceName: sr.source_name || `Source #${sr.source_id}`,
            status: sr.status,
            chunkCount: sr.chunk_count ?? 0,
          });
        }
        commitTrackedRuns(Array.from(next.values()));
      })
      .catch(() => {
        // ignore if offline or unauthenticated
      });
  }, [commitTrackedRuns]);

  // Poll active runs globally while any run is running
  useEffect(() => {
    if (trackedRuns.length === 0) return;
    let cancelled = false;

    const timer = setInterval(async () => {
      if (cancelled) return;
      const snapshot = trackedRunsRef.current;
      const updates = new Map<number, IndexRunItem | "drop">();

      await Promise.all(
        snapshot.map(async (tr) => {
          try {
            const fresh = await api.getIndexRun(tr.id);
            transientErrorsRef.current.delete(tr.id);
            updates.set(tr.id, fresh);
          } catch (err: any) {
            const msg = String(err?.message || "");
            const isTransient = /\(50[234]\)|Failed to fetch|NetworkError/i.test(msg);
            const tries = (transientErrorsRef.current.get(tr.id) || 0) + 1;
            if (isTransient && tries < 6) {
              transientErrorsRef.current.set(tr.id, tries);
            } else {
              updates.set(tr.id, "drop");
            }
          }
        })
      );

      if (cancelled || updates.size === 0) return;
      let anyFinished = false;
      const remaining: TrackedIndexRun[] = [];

      for (const item of trackedRunsRef.current) {
        const upd = updates.get(item.id);
        if (!upd) {
          remaining.push(item);
          continue;
        }
        if (upd === "drop") {
          anyFinished = true;
          continue;
        }
        if (upd.status === "completed") {
          anyFinished = true;
          notifyOnce(
            item.id,
            `Indexing completed: "${item.sourceName}" (${upd.chunk_count ?? item.chunkCount} chunks).`,
            "success",
            3500
          );
        } else if (upd.status === "failed") {
          anyFinished = true;
          notifyOnce(
            item.id,
            upd.error || `Indexing failed for "${item.sourceName}".`,
            "error",
            4000
          );
        } else {
          remaining.push({
            ...item,
            status: upd.status,
            chunkCount: upd.chunk_count ?? item.chunkCount,
          });
        }
      }

      commitTrackedRuns(remaining);
      if (anyFinished) {
        emitRunComplete();
      }
    }, 1500);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [trackedRuns.length, commitTrackedRuns, notifyOnce, emitRunComplete]);

  const activeSourceIds = trackedRuns.map((r) => r.sourceId);
  const isBatchActive = trackedRuns.length > 0;
  const totalChunks = trackedRuns.reduce((sum, r) => sum + (r.chunkCount || 0), 0);

  return (
    <IndexingContext.Provider
      value={{ trackedRuns, activeSourceIds, isBatchActive, trackRuns, subscribeRunComplete }}
    >
      {children}

      {/* Persistent Cross-Page Live Indexing Progress Toast */}
      {trackedRuns.length > 0 && (
        <div className="fixed bottom-20 md:bottom-4 right-4 z-[45] max-w-sm w-full px-4 sm:px-0 pointer-events-none">
          <div className="pointer-events-auto flex items-center gap-3 px-4 py-3 rounded-[14px] bg-carbon border border-primary/40 shadow-card text-xs text-fg">
            <Loader2 className="w-4 h-4 text-primary animate-spin shrink-0" />
            <div className="min-w-0 flex-1">
              <div className="font-semibold truncate">
                {trackedRuns.length === 1
                  ? `Indexing "${trackedRuns[0].sourceName}"…`
                  : `Indexing ${trackedRuns.length} documents…`}
              </div>
              <div className="text-[11px] text-muted mt-0.5">
                {totalChunks > 0 ? `${totalChunks} chunks embedded so far` : "Chunking and embedding in background…"}
              </div>
            </div>
          </div>
        </div>
      )}
    </IndexingContext.Provider>
  );
}
