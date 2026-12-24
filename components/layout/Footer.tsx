import Link from "next/link";
import { USE_MOCK, API_URL } from "@/lib/api";
import { RidgeLine } from "@/components/ui/RidgeLine";
import { Wordmark } from "./Navbar";

const COLS = [
  { h: "Destinations", items: ["Leh Ladakh", "Shimla", "Kasauli", "Dehradun"] },
  { h: "Travel", items: ["Treks", "High camps", "Road journeys", "Winter departures"] },
  { h: "Company", items: ["Our approach", "Trek leaders", "Safety", "Contact"] },
];

export function Footer() {
  return (
    <footer className="border-t border-line">
      <RidgeLine className="-mb-px" />
      <div className="container-x grid gap-12 py-16 md:grid-cols-[1.4fr_repeat(3,1fr)]">
        <div>
          <Wordmark />
          <p className="mt-4 max-w-xs text-sm leading-relaxed text-muted">Small-group journeys in the Indian Himalaya, planned around altitude and season.</p>
        </div>
        {COLS.map((c) => (
          <div key={c.h}>
            <h3 className="text-sm font-medium">{c.h}</h3>
            <ul className="mt-4 space-y-3 text-sm text-muted">{c.items.map((i) => <li key={i}>{i}</li>)}</ul>
          </div>
        ))}
      </div>
      <div className="container-x flex flex-wrap items-center justify-between gap-4 border-t border-line py-6 text-xs text-faint">
        <span>© {new Date().getFullYear()} MountTrave. Photography from Unsplash. Journeys, prices and dates are sample data. <Link href="/privacy" className="underline underline-offset-4 transition hover:text-ink">Privacy</Link></span>
        <span className="inline-flex items-center gap-2">
          <span className={`h-1.5 w-1.5 rounded-full ${USE_MOCK ? "bg-warning" : "bg-positive"}`} />
          {USE_MOCK ? "Sample data" : `API ${API_URL}`}
        </span>
      </div>
    </footer>
  );
}
