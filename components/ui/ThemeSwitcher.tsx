"use client";

import { motion } from "framer-motion";
import { useEffect, useState } from "react";

export const THEMES = [
  { id: "alpine", label: "Alpine Editorial", swatch: ["#f6f6f3", "#1f3b4d"] },
  { id: "obsidian", label: "Obsidian Luxury", swatch: ["#0d0e10", "#d6c3a0"] },
  { id: "earth", label: "Warm Earth", swatch: ["#efe8dd", "#a4472a"] },
] as const;
type ThemeId = (typeof THEMES)[number]["id"];

/** Segmented pill that swaps the [data-theme] token set on <html> and remembers the choice. */
export function ThemeSwitcher() {
  const [theme, setTheme] = useState<ThemeId>("alpine");

  useEffect(() => {
    const t = document.documentElement.dataset.theme as ThemeId | undefined;
    if (t && THEMES.some((x) => x.id === t)) setTheme(t);
  }, []);

  const pick = (id: ThemeId) => {
    setTheme(id);
    document.documentElement.dataset.theme = id;
    try { localStorage.setItem("mt-theme", id); } catch { /* storage blocked */ }
  };

  return (
    <div role="radiogroup" aria-label="Visual style" className="flex h-9 items-center gap-0.5 rounded-full border border-line bg-canvas/60 p-1">
      {THEMES.map((t) => (
        <button
          key={t.id}
          role="radio"
          aria-checked={theme === t.id}
          title={t.label}
          onClick={() => pick(t.id)}
          className="relative grid h-7 w-7 place-items-center rounded-full"
        >
          {theme === t.id && <motion.span layoutId="theme-pill" className="absolute inset-0 rounded-full bg-surface shadow-e1" transition={{ type: "spring", stiffness: 400, damping: 30 }} />}
          <span className="relative h-3.5 w-3.5 overflow-hidden rounded-full border border-line-strong" style={{ background: `linear-gradient(135deg, ${t.swatch[0]} 50%, ${t.swatch[1]} 50%)` }} />
          <span className="sr-only">{t.label}</span>
        </button>
      ))}
    </div>
  );
}
