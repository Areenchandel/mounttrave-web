"use client";

import { ChevronDown, LogOut, Mountain, Ticket } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { logout, useUser } from "@/lib/auth";

const item = "flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm transition hover:bg-canvas";

/** "Login" when logged out. The name and a menu when logged in. */
export function UserMenu() {
  const user = useUser();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", escape); };
  }, [open]);

  if (user === undefined) return <span className="h-10 w-16" />; // not known until the page has loaded
  if (!user) return <Link href="/login/" className="inline-flex h-10 items-center rounded-full px-4 text-sm font-medium transition hover:bg-[color-mix(in_srgb,currentColor_10%,transparent)]">Login</Link>;

  return (
    <div ref={box} className="relative">
      <button onClick={() => setOpen(!open)} aria-expanded={open} aria-label={`Account: ${user.name}`}
        className="flex h-10 items-center gap-2 rounded-full pl-1 pr-2 text-sm font-medium transition hover:bg-[color-mix(in_srgb,currentColor_10%,transparent)]">
        <span className="grid h-8 w-8 place-items-center rounded-full bg-accent text-[13px] text-accent-ink">{user.name.trim().charAt(0).toUpperCase()}</span>
        <span className="hidden max-w-28 truncate sm:block">{user.is_demo ? user.name : user.name.trim().split(/\s+/)[0]}</span>
        <ChevronDown className={`h-4 w-4 transition ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>
      {open && (
        <div className="absolute right-0 top-12 z-50 w-60 rounded-2xl bg-surface p-2 text-ink shadow-e3">
          <div className="mb-2 border-b border-line px-3 pb-3 pt-2">
            <p className="truncate text-sm font-medium">{user.name}</p>
            <p className="truncate text-xs text-muted">{user.email}</p>
          </div>
          <Link href="/bookings/" className={item}><Ticket className="h-4 w-4 text-muted" />My Bookings</Link>
          {user.role === "ADMIN" && <Link href="/admin/" className={item}><Mountain className="h-4 w-4 text-muted" />Admin Panel</Link>}
          <button onClick={() => { setOpen(false); logout(); }} className={item}><LogOut className="h-4 w-4 text-muted" />Logout</button>
        </div>
      )}
    </div>
  );
}
