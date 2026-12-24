/** Who is logged in: the JWT and the user, kept in localStorage and in sync across tabs. */
"use client";

import { useSyncExternalStore } from "react";
import type { User } from "./types";

interface Session { token: string; user: User }

const KEY = "mt-session";
const listeners = new Set<() => void>();
let raw: string | null = null;
let session: Session | null = null;

function read(): Session | null {
  let now: string | null = null;
  try { now = localStorage.getItem(KEY); } catch { return session; /* storage blocked: logged in for this visit only */ }
  if (now !== raw) {
    raw = now;
    try { session = now ? (JSON.parse(now) as Session) : null; } catch { session = null; }
  }
  return session;
}

export function saveSession(next: Session | null) {
  session = next;
  raw = next && JSON.stringify(next);
  try {
    if (raw) localStorage.setItem(KEY, raw);
    else localStorage.removeItem(KEY);
  } catch { /* storage blocked */ }
  listeners.forEach((f) => f());
}

export const getToken = () => (typeof window === "undefined" ? null : read()?.token ?? null);
export const logout = () => saveSession(null);

function subscribe(f: () => void) {
  listeners.add(f);
  window.addEventListener("storage", f);
  return () => { listeners.delete(f); window.removeEventListener("storage", f); };
}

/** The logged-in user, null when logged out, undefined while the page is still loading. */
export const useUser = (): User | null | undefined => useSyncExternalStore(subscribe, () => read()?.user ?? null, () => undefined);
