/**
 * Live updates over one WebSocket (/ws/treks): seat counts for everyone, and the status of this visitor's booking.
 *
 * The socket only makes news arrive sooner. It can be blocked, asleep or cut, so the page keeps asking the API over
 * HTTP as well: often while the socket is down, rarely while it is up.
 */
"use client";

import { useEffect, useSyncExternalStore } from "react";
import { API_URL, USE_MOCK } from "./api";
import { getToken } from "./auth";
import type { BookingStatus, Departure } from "./types";

interface SeatNews { type: "seats"; slug: string; departure_id: string; seats_left: number; seats_total: number; seats_version: number }
type News = SeatNews | { type: "booking"; id: string; status: BookingStatus } | { type: "resync" } | { type: "ping" };

const SILENCE_MS = 60_000;  // the server says something every 25 s, so this long without a word means a dead connection
const HIDDEN_MS = 60_000;   // a tab in the background gives its place on the small server back after this
const RETRY_MAX_MS = 30_000;

const seats = new Map<string, SeatNews>();                       // newest news per departure
const seatListeners = new Set<() => void>();
const resyncListeners = new Set<() => void>();
const stateListeners = new Set<() => void>();
const watched = new Map<string, (status: BookingStatus) => void>();

let users = 0;
let socket: WebSocket | null = null;
let connected = false;
let missedNews = false; // since the last time the socket was open
let failures = 0;
let retry: ReturnType<typeof setTimeout> | undefined;
let silence: ReturnType<typeof setTimeout> | undefined;
let hidden: ReturnType<typeof setTimeout> | undefined;

function setConnected(v: boolean) {
  if (connected === v) return;
  connected = v;
  stateListeners.forEach((f) => f());
}

function ask(id: string) {
  if (connected) socket?.send(JSON.stringify({ type: "watch", booking_id: id, token: getToken() }));
}

function heard() {
  clearTimeout(silence);
  silence = setTimeout(() => drop(true), SILENCE_MS);
}

function receive(news: News) {
  if (news.type === "seats") {
    // Two bookings at once can be announced in the wrong order. The higher version is the newer one.
    if (news.seats_version <= (seats.get(news.departure_id)?.seats_version ?? -1)) return;
    seats.set(news.departure_id, news);
    seatListeners.forEach((f) => f());
  } else if (news.type === "booking") {
    watched.get(news.id)?.(news.status);
  } else if (news.type === "resync") {
    setTimeout(() => resyncListeners.forEach((f) => f()), Math.random() * 3000); // not every visitor in the same instant
  }
}

/** Forget the current socket, and try again later if asked to. */
function drop(again: boolean) {
  const old = socket;
  socket = null;
  clearTimeout(silence);
  clearTimeout(retry);
  missedNews = true;
  setConnected(false);
  old?.close();
  if (!again || !users) return;
  // 1 s, 2 s, 4 s ... with a random part, so visitors don't all return together after a restart.
  const wait = Math.min(1000 * 2 ** failures++, RETRY_MAX_MS) * (0.5 + Math.random() / 2);
  retry = setTimeout(open, wait);
}

function open() {
  if (socket || !users || document.hidden) return; // onVisibility opens it when the tab is looked at
  clearTimeout(retry);
  let s: WebSocket;
  try {
    const url = new URL("/ws/treks", new URL(API_URL, window.location.href));
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    s = socket = new WebSocket(url);
  } catch {
    return; // sockets are switched off in this browser: HTTP does the job
  }
  s.onopen = () => {
    if (s !== socket) return;
    setConnected(true);
    heard();
    watched.forEach((_, id) => ask(id));
    if (missedNews) receive({ type: "resync" });
    missedNews = false;
  };
  s.onmessage = (e) => {
    if (s !== socket) return;
    failures = 0; // reset by a message, not by opening: a server that hangs up at once must not be called every second
    heard();
    try { receive(JSON.parse(e.data as string) as News); } catch { /* a newer API may send something this page doesn't know */ }
  };
  s.onclose = () => { if (s === socket) drop(true); };
}

function onVisibility() {
  clearTimeout(hidden);
  if (document.hidden) hidden = setTimeout(() => drop(false), HIDDEN_MS);
  else if (!socket) { failures = 0; open(); }
}

const subscribeState = (f: () => void) => { stateListeners.add(f); return () => { stateListeners.delete(f); }; };

/** True while the socket is open. */
export const useLiveConnected = () => useSyncExternalStore(subscribeState, () => connected, () => false);

/** Keeps the socket open while the page is shown. `onSeats`: apply `withLiveSeats` again. `onResync`: news was missed, load again. */
export function useLiveSeats(onSeats: () => void, onResync?: () => void) {
  useEffect(() => {
    if (USE_MOCK) return;
    seatListeners.add(onSeats);
    if (onResync) resyncListeners.add(onResync);
    if (users++ === 0) { document.addEventListener("visibilitychange", onVisibility); open(); }
    return () => {
      seatListeners.delete(onSeats);
      if (onResync) resyncListeners.delete(onResync);
      if (--users === 0) {
        document.removeEventListener("visibilitychange", onVisibility);
        clearTimeout(hidden);
        drop(false);
        missedNews = false;
      }
    };
  }, [onSeats, onResync]);
}

/** Calls back with the booking's status now and whenever it changes. Returns the function that stops it. */
export function watchBooking(id: string, onStatus: (status: BookingStatus) => void) {
  watched.set(id, onStatus);
  ask(id);
  return () => { watched.delete(id); };
}

/** Seat counts as last heard, unless the ones given are newer. Returns the same array when nothing changes. */
export function liveDepartures(departures: Departure[]): Departure[] {
  let changed = false;
  const out = departures.map((d) => {
    const n = seats.get(d.id);
    if (!n || n.seats_version <= (d.seats_version ?? -1)) return d;
    changed = true;
    return { ...d, seats_left: n.seats_left, seats_total: n.seats_total, seats_version: n.seats_version };
  });
  return changed ? out : departures;
}

/** `liveDepartures` for a whole journey, including its next departure (same rule as the API: the first with a free seat). */
export function withLiveSeats<T extends { departures: Departure[]; next_departure: Departure | null }>(j: T): T {
  const departures = liveDepartures(j.departures);
  return departures === j.departures ? j : { ...j, departures, next_departure: departures.find((d) => d.seats_left > 0) ?? null };
}
