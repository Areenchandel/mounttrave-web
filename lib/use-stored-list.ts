"use client";

import { useCallback, useEffect, useState } from "react";

/** A list of slugs kept in localStorage and in sync across tabs. With `max`, adding to a full list does nothing. */
export function useStoredList(key: string, max = Infinity) {
  const [list, setList] = useState<string[]>([]);

  useEffect(() => {
    const read = () => {
      try {
        const v: unknown = JSON.parse(localStorage.getItem(key) ?? "[]");
        setList(Array.isArray(v) ? v.filter((x): x is string => typeof x === "string").slice(0, max) : []);
      } catch { setList([]); }
    };
    read();
    const on = (e: StorageEvent) => { if (e.key === key) read(); };
    window.addEventListener("storage", on);
    return () => window.removeEventListener("storage", on);
  }, [key, max]);

  const save = useCallback((next: string[]) => {
    setList(next);
    try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* storage blocked: keep it for this visit */ }
  }, [key]);

  const toggle = useCallback((slug: string) => {
    save(list.includes(slug) ? list.filter((s) => s !== slug) : list.length < max ? [...list, slug] : list);
  }, [list, max, save]);

  return { list, toggle, clear: useCallback(() => save([]), [save]), full: list.length >= max };
}
