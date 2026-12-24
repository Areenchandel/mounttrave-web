"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Menu, X } from "lucide-react";
import { useEffect, useState } from "react";
import { ThemeSwitcher } from "@/components/ui/ThemeSwitcher";
import { Button } from "@/components/ui/primitives";
import { UserMenu } from "./UserMenu";

const LINKS = [
  { href: "#destinations", label: "Destinations" },
  { href: "#journeys", label: "Journeys" },
  { href: "#experiences", label: "Experiences" },
  { href: "#approach", label: "Our approach" },
];

export function Wordmark({ className = "" }: { className?: string }) {
  return (
    <span className={`flex items-center gap-2 ${className}`}>
      <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden>
        <path d="M2 20 9 7l4 6 2.5-3.5L22 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      </svg>
      <span className="font-serif text-[22px] leading-none tracking-tight">MountTrave</span>
    </span>
  );
}

/** Floating pill navbar: transparent over the hero, solid surface once you scroll. */
export function Navbar({ onPlan }: { onPlan: () => void }) {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 24);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  const solid = scrolled || open;
  return (
    <header className="fixed inset-x-0 top-3 z-40 px-3 sm:top-4">
      <nav
        aria-label="Main"
        className={`mx-auto flex h-14 max-w-5xl items-center justify-between gap-4 rounded-full pl-5 pr-2 transition-all duration-500 ${
          solid ? "bg-surface/85 text-ink shadow-e2 backdrop-blur-xl" : "bg-black/15 text-white ring-1 ring-white/15 backdrop-blur-md"}`}
      >
        <a href="#top" aria-label="MountTrave home"><Wordmark /></a>
        <ul className="hidden items-center gap-1 lg:flex">
          {LINKS.map((l) => (
            <li key={l.href}>
              <a href={l.href} className={`rounded-full px-3.5 py-2 text-sm transition ${solid ? "text-muted hover:text-ink" : "text-white/80 hover:text-white"}`}>{l.label}</a>
            </li>
          ))}
        </ul>
        <div className="flex items-center gap-2">
          <div className="hidden sm:block"><ThemeSwitcher /></div>
          <UserMenu />
          <div className="hidden sm:block"><Button onClick={onPlan} variant={solid ? "primary" : "inverse"} className="h-10">Plan a journey</Button></div>
          <button onClick={() => setOpen(!open)} aria-expanded={open} aria-label={open ? "Close menu" : "Open menu"}
            className="grid h-10 w-10 place-items-center rounded-full lg:hidden">
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </nav>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}
            className="mx-auto mt-2 max-w-5xl rounded-3xl bg-surface p-3 text-ink shadow-e3 lg:hidden">
            {LINKS.map((l) => (
              <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="block rounded-2xl px-4 py-3 text-base hover:bg-canvas">{l.label}</a>
            ))}
            <div className="mt-2 flex items-center justify-between border-t border-line px-4 pt-4">
              <span className="text-sm text-muted">Visual style</span>
              <ThemeSwitcher />
            </div>
            <Button onClick={() => { setOpen(false); onPlan(); }} className="mt-4 w-full">Plan a journey</Button>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
