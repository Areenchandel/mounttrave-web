"use client";

import { Loader2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/primitives";
import { api, ApiError, fmtDate, inr } from "@/lib/api";
import type { Departure, JourneySummary } from "@/lib/types";
import { AccountPage } from "./AccountPage";

/** A number with a Save button that shows up once it is changed. */
function NumberField({ label, value, onSave }: { label: string; value: number; onSave: (n: number) => Promise<unknown> }) {
  const [text, setText] = useState(String(value));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  useEffect(() => setText(String(value)), [value]);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^[1-9]\d*$/.test(text)) return setError("Enter a whole number above 0");
    setBusy(true); setError(undefined);
    try { await onSave(Number(text)); } catch (err) { setError((err as ApiError).message); } finally { setBusy(false); }
  };

  return (
    <form onSubmit={save} noValidate className="flex flex-wrap items-center gap-2">
      <input aria-label={label} aria-invalid={!!error} inputMode="numeric" value={text} disabled={busy} onChange={(e) => { setText(e.target.value); setError(undefined); }}
        className="h-10 w-24 rounded-xl border border-line bg-canvas px-3 text-right text-base tabular-nums transition focus:border-ink focus:outline-none" />
      {text !== String(value) && <Button type="submit" disabled={busy} className="h-10">{busy ? <Loader2 className="h-4 w-4 animate-spin" aria-label="Saving" /> : "Save"}</Button>}
      {error && <p role="alert" className="w-full text-sm text-warning">{error}</p>}
    </form>
  );
}

function Treks({ demo }: { demo: boolean }) {
  const [treks, setTreks] = useState<JourneySummary[]>();
  const [error, setError] = useState<string>();
  const load = useCallback(() => {
    setError(undefined);
    api.getJourneys(true).then((r) => setTreks(r.items)).catch((e: ApiError) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  const change = (slug: string, edit: (t: JourneySummary) => JourneySummary) => setTreks((all) => all?.map((t) => (t.slug === slug ? edit(t) : t)));
  const savePrice = async (slug: string, n: number) => { const { price } = await api.setPrice(slug, n); change(slug, (t) => ({ ...t, price })); };
  const saveSeats = async (slug: string, old: Departure, n: number) => {
    const d = await api.setSeats(old, n);
    change(slug, (t) => ({ ...t, departures: t.departures.map((x) => (x.id === d.id ? d : x)) }));
  };

  if (!treks) return error
    ? <div role="alert"><p className="mb-4 text-sm text-warning">{error}</p><Button variant="secondary" onClick={load}>Try again</Button></div>
    : <div className="grid gap-4 lg:grid-cols-2" aria-label="Loading">{[0, 1, 2, 3].map((i) => <div key={i} className="h-56 animate-pulse rounded-card bg-raised" />)}</div>;

  return (
    <>
      {demo && <p className="mb-6 max-w-xl text-sm leading-relaxed text-muted">The demo admin can change seats, always leaving 1 to 20 free. Prices are view only.</p>}
      <ul className="grid gap-4 lg:grid-cols-2">
        {treks.map((t) => (
          <li key={t.slug} className="rounded-card bg-surface p-6 shadow-e1">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div><h2 className="font-serif text-2xl leading-tight">{t.name}</h2><p className="mt-1 text-sm text-muted">{t.region} · {t.difficulty}</p></div>
              <div className="flex items-center gap-3 text-sm"><span className="text-muted">Price {demo ? "" : "₹"}</span>
                {demo ? <span className="font-medium tabular-nums">{inr(t.price)}</span> : <NumberField label={`Price of ${t.name}`} value={t.price} onSave={(n) => savePrice(t.slug, n)} />}
              </div>
            </div>
            <table className="mt-5 w-full text-sm">
              <thead><tr className="text-left text-muted"><th className="pb-2 pr-3 font-normal">Departure</th><th className="pb-2 pr-3 font-normal">Free</th><th className="pb-2 font-normal">Seats in total</th></tr></thead>
              <tbody>
                {t.departures.map((d) => (
                  <tr key={d.id} className="border-t border-line align-top">
                    <td className="py-4 pr-3">{fmtDate(d.date)}</td>
                    <td className={`py-4 pr-3 tabular-nums ${d.seats_left <= 4 ? "text-warning" : ""}`}>{d.seats_left}</td>
                    <td className="w-48 py-2"><NumberField label={`Seats on ${t.name}, ${fmtDate(d.date)}`} value={d.seats_total} onSave={(n) => saveSeats(t.slug, d, n)} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </li>
        ))}
      </ul>
    </>
  );
}

export const AdminPanel = () => (
  <AccountPage title="Admin Panel" sub="Prices and seats of every trek. Changes are live on the site at once.">
    {(user) => (user.role === "ADMIN" ? <Treks demo={user.is_demo} /> : <p className="text-sm text-muted">This page needs an admin account.</p>)}
  </AccountPage>
);
