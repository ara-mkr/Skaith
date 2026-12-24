"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Job } from "@/lib/api";
import { REFRESH_EVENT } from "@/lib/commands";

export interface Loaded<T> {
  data: T | null;
  error: string;
  reload: () => Promise<void>;
}

/** A skeleton shows after 200 ms (see globals.css). Once it shows it stays for 300 ms, so it never flickers. */
const SKELETON = { after: 200, until: 500 };

/** Fetch now and again every `ms`. Keeps showing the last good data while a refresh fails. */
export function useApi<T>(path: string | null, ms = 0): Loaded<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const wanted = useRef(path);
  const waiting = useRef(false);
  const asked = useRef<number | null>(null);
  useEffect(() => {
    wanted.current = path;
  }, [path]);

  const reload = useCallback(async () => {
    if (path === null) return;
    try {
      const next = await api<T>(path);
      const took = asked.current === null ? 0 : Date.now() - asked.current;
      if (took > SKELETON.after && took < SKELETON.until) await new Promise((done) => setTimeout(done, SKELETON.until - took));
      asked.current = null;
      if (wanted.current !== path) return;
      setData(next);
      setError("");
    } catch (e) {
      if (wanted.current === path) setError(e instanceof Error ? e.message : "Could not load this");
    }
  }, [path]);

  useEffect(() => {
    setData(null);
    setError("");
    asked.current = Date.now();
    void reload();
  }, [reload]);

  useEffect(() => {
    if (!ms) return;
    waiting.current = false;
    const timer = setInterval(() => {
      if (document.hidden || waiting.current) return; // a slow answer must not pile up requests
      waiting.current = true;
      void reload().finally(() => {
        waiting.current = false;
      });
    }, ms);
    return () => clearInterval(timer);
  }, [reload, ms]);

  useEffect(() => {
    const again = () => void reload();
    window.addEventListener(REFRESH_EVENT, again);
    return () => window.removeEventListener(REFRESH_EVENT, again);
  }, [reload]);

  return { data, error, reload };
}

/** Follow one background job until it ends, then call `onDone` once. */
export function useJob(onDone: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  }, [onDone]);
  const id = job?.id;
  const active = job?.status === "queued" || job?.status === "running";

  useEffect(() => {
    if (!id || !active) return;
    const timer = setInterval(async () => {
      try {
        const next = await api<Job>(`/jobs/${id}`);
        setJob(next);
        if (next.status === "done") done.current(next);
      } catch {
        // The next tick retries; a dropped poll does not mean the job failed.
      }
    }, 400);
    return () => clearInterval(timer);
  }, [id, active]);

  return { job, active, follow: setJob };
}

export function useSize<E extends HTMLElement>() {
  const ref = useRef<E | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, size.width, size.height] as const;
}
