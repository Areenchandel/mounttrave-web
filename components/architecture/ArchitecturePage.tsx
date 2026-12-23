import { ArrowLeft, ArrowUpRight, Check, Undo2 } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { Footer } from "@/components/layout/Footer";
import { Wordmark } from "@/components/layout/Navbar";
import { SectionHead } from "@/components/ui/primitives";
import { ThemeSwitcher } from "@/components/ui/ThemeSwitcher";
import {
  ACCOUNTS, CACHE_NOTES, CAPACITY, COSTS, FAILURES, INDEXES, LIMITS, LIVE_CHECK, PIPELINE, PLACES, RELEASES, REPO, source, TERRAFORM, WHERE,
} from "@/lib/architecture";
import { BookingFlow } from "./BookingFlow";

const CONTENTS = [
  ["#booking", "What happens to a booking"],
  ["#release", "How code goes live"],
  ["#canary", "How a bad release is caught"],
  ["#accounts", "Accounts and limits"],
  ["#cache", "What makes it faster"],
  ["#terraform", "The cloud queue as code"],
  ["#where", "What runs where"],
  ["#cost", "Why it costs $0"],
];
const SLOWEST = Math.max(...RELEASES.map((r) => r.seconds));
const HIGHEST = Math.max(...CAPACITY.map((c) => c.upTo));

const Section = ({ id, children }: { id: string; children: ReactNode }) => <section id={id} className="scroll-mt-8 pb-24 sm:pb-32">{children}</section>;

const Points = ({ items }: { items: { what: string; why: string }[] }) => (
  <dl className="grid gap-10 md:grid-cols-3">
    {items.map((i) => <div key={i.what}><dt className="font-medium">{i.what}</dt><dd className="mt-3 text-sm leading-relaxed text-muted">{i.why}</dd></div>)}
  </dl>
);

function Out({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm font-medium underline decoration-line-strong underline-offset-4 transition hover:decoration-current">
      {children}<ArrowUpRight className="h-4 w-4" aria-hidden />
    </a>
  );
}

function Shot({ file, alt, children }: { file: string; alt: string; children: ReactNode }) {
  return (
    <figure>
      <a href={`/lab/${file}`} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-card shadow-e1">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`/lab/${file}`} alt={alt} width={1356} height={588} loading="lazy" className="block h-auto w-full" />
      </a>
      <figcaption className="mt-4 text-sm leading-relaxed text-muted">{children}</figcaption>
    </figure>
  );
}

export function ArchitecturePage() {
  return (
    <>
      <header className="container-x flex h-20 items-center justify-between gap-4">
        <Link href="/" aria-label="MountTrave home"><Wordmark /></Link>
        <div className="flex items-center gap-4">
          <Link href="/" className="hidden items-center gap-2 text-sm text-muted transition hover:text-ink sm:flex"><ArrowLeft className="h-4 w-4" />Back to the site</Link>
          <ThemeSwitcher />
        </div>
      </header>

      <main className="container-x">
        <section className="grid gap-12 pb-20 pt-16 sm:pb-28 sm:pt-24 lg:grid-cols-[1fr_auto] lg:items-end lg:gap-20">
          <div>
            <h1 className="max-w-3xl font-serif text-[clamp(2.8rem,7vw,5.5rem)] leading-[1] tracking-[-0.01em]">How MountTrave works.</h1>
            <p className="mt-6 max-w-xl leading-relaxed text-muted">
              MountTrave is a trek booking site built as a cloud and DevOps project. The live site runs on free plans.
              A Kubernetes lab on a laptop shows how the same API would be released more carefully.
            </p>
            <div className="mt-8 flex flex-wrap gap-x-8 gap-y-3"><Out href={REPO}>Source code</Out><Out href="/status/">Live status</Out></div>
          </div>
          <nav aria-label="On this page" className="lg:w-72">
            <ul>{CONTENTS.map(([href, label]) => (
              <li key={href} className="border-t border-line last:border-b"><a href={href} className="block py-3 text-sm text-muted transition hover:text-ink">{label}</a></li>
            ))}</ul>
          </nav>
        </section>

        <Section id="booking">
          <SectionHead eyebrow="Live site" title="What happens to a booking" />
          <BookingFlow />
          <p className="mt-8 max-w-2xl text-sm leading-relaxed text-muted">{LIVE_CHECK}</p>
          <h3 className="mb-8 mt-20 font-serif text-3xl">When something goes wrong</h3>
          <dl className="grid gap-x-16 gap-y-10 md:grid-cols-2">
            {FAILURES.map((f) => <div key={f.when}><dt className="font-medium">{f.when}</dt><dd className="mt-2 text-sm leading-relaxed text-muted">{f.then}</dd></div>)}
          </dl>
          <div className="mt-10 flex flex-wrap gap-x-8 gap-y-3">
            <Out href={source("backend/app/services/bookings.py")}>Read the booking code</Out><Out href={source("docs/postmortem-api-asleep.md")}>Read about a real outage</Out>
          </div>
        </Section>

        <Section id="release">
          <SectionHead eyebrow="GitHub Actions" title="How code goes live" />
          <ol className="grid lg:grid-cols-5">
            {PIPELINE.map((s, i) => (
              <li key={s.title} className="relative border-l border-line-strong pb-10 pl-7 last:pb-0 lg:border-l-0 lg:border-t lg:pb-0 lg:pl-0 lg:pr-7 lg:pt-7">
                <span aria-hidden className={`absolute -left-[5px] top-1.5 h-[9px] w-[9px] rounded-full lg:-top-[5px] lg:left-0 ${i === PIPELINE.length - 1 ? "bg-positive" : "bg-accent"}`} />
                <h3 className="font-medium">{s.title}</h3>
                {s.time && <p className="mt-1 text-sm tabular-nums">{s.time}</p>}
                <p className="mt-2 text-sm leading-relaxed text-muted">{s.text}</p>
              </li>
            ))}
          </ol>
          <p className="mt-12 max-w-2xl text-sm leading-relaxed text-muted">
            A serious vulnerability fails the pipeline if a fix for it exists. Images from main are stored on GitHub&apos;s registry under their commit,
            so the lab can run exactly what was tested. Times are from the run on main on 23 December 2026.
          </p>
          <div className="mt-6 flex flex-wrap gap-x-8 gap-y-3"><Out href={`${REPO}/actions/workflows/ci.yml`}>See the latest runs</Out><Out href={source(".github/workflows/ci.yml")}>Read the pipeline</Out></div>
        </Section>

        <Section id="canary">
          <SectionHead eyebrow="Kubernetes lab, not the live site" title="How a bad release is caught" />
          <p className="max-w-2xl leading-relaxed text-muted">
            In the lab, a release is one Git commit. ArgoCD applies it, and Argo Rollouts sends the new version 20% of the traffic first.
            Every 10 seconds Prometheus is asked two things about that version alone: are under 5% of requests failing, and do 95% of them finish within
            half a second? On the third bad answer, all traffic goes back to the old version.
          </p>

          <ul className="mt-12 rounded-card bg-surface px-7 py-2 shadow-e1 sm:px-8">
            {RELEASES.map((r) => (
              <li key={r.name} className="grid gap-x-16 gap-y-5 border-t border-line py-8 first:border-t-0 md:grid-cols-2 md:items-center">
                <div><h3 className="font-serif text-2xl leading-tight">{r.name}</h3><p className="mt-2 text-sm leading-relaxed text-muted">{r.text}</p></div>
                <div>
                  <p className="flex items-baseline justify-between gap-4">
                    <span className="flex items-center gap-2 text-sm font-medium">
                      {r.good ? <Check className="h-4 w-4 text-positive" aria-hidden /> : <Undo2 className="h-4 w-4 text-warning" aria-hidden />}{r.end}
                    </span>
                    <span className="font-serif text-3xl leading-none tabular-nums">{r.seconds} s</span>
                  </p>
                  <div className="mt-3 h-2 rounded-full bg-line" aria-hidden>
                    <div className={`h-full rounded-full ${r.good ? "bg-positive" : "bg-warning"}`} style={{ width: `${(r.seconds / SLOWEST) * 100}%` }} />
                  </div>
                </div>
              </li>
            ))}
          </ul>
          <p className="mt-5 text-sm text-muted">Measured on a Windows laptop with 16 GB of memory, 23 December 2026. The broken version fails 30% of its requests on purpose.</p>

          <div className="mt-16 grid gap-10 lg:grid-cols-2">
            <Shot file="grafana-traffic.webp" alt="Grafana chart of requests per second. The new version takes 2 of 10 requests, then 5 of 10, then all of them. A later release starts at 2 of 10.">
              A healthy release moves from 20% to 50% of the traffic, then takes over. At the right edge, a broken one starts at 20%.
            </Shot>
            <Shot file="grafana-errors.webp" alt="Grafana chart of error rate. The new version of the last release climbs to about 40% errors while the stable version stays at zero.">
              The broken version climbs to about 40% errors while the old one stays at zero. The dashed line is the 5% limit.
            </Shot>
          </div>
          <p className="mt-5 text-sm text-muted">Grafana, from a test of the same lab on a cloud machine before the laptop run. The far left shows the end of an earlier release.</p>

          <div className="mt-16 grid gap-10 md:grid-cols-2 md:gap-16">
            <div>
              <h3 className="font-serif text-3xl">Why health checks weren&apos;t enough</h3>
              <p className="mt-4 text-sm leading-relaxed text-muted">The broken version answers its health checks, so Kubernetes alone would have given it to everyone. Only the results of real requests show the problem.</p>
            </div>
            <div>
              <h3 className="font-serif text-3xl">A bug the charts found</h3>
              <p className="mt-4 text-sm leading-relaxed text-muted">In early tests the old version showed errors too. ArgoCD was erasing the label Argo Rollouts puts in the routing rules to tell the versions apart, so “old” traffic also reached the broken pods. Charting each version separately made it visible.</p>
            </div>
          </div>
          <div className="mt-10"><Out href={source("infra/README.md")}>Run the lab yourself</Out></div>
        </Section>

        <Section id="accounts">
          <SectionHead eyebrow="In the live API" title="Accounts and limits" />
          <Points items={ACCOUNTS} />
          <div className="mt-10"><Out href={source("backend/README.md")}>Read how sign-in and limits work</Out></div>
        </Section>

        <Section id="cache">
          <SectionHead eyebrow="Tests, not run on the live site" title="What makes it faster" />
          <p className="max-w-2xl leading-relaxed text-muted">
            The free server has a tenth of a processor, and visitors keep asking for the same trek lists. The API now keeps its finished
            answers in Redis and clears them after every booking. This is how many requests a second it handled, with 95% of them finishing within half a second.
          </p>
          <ul className="mt-12 rounded-card bg-surface px-7 py-2 shadow-e1 sm:px-8">
            {CAPACITY.map((c) => (
              <li key={c.name} className="grid gap-x-16 gap-y-5 border-t border-line py-8 first:border-t-0 md:grid-cols-2 md:items-center">
                <div><h3 className="font-serif text-2xl leading-tight">{c.name}</h3><p className="mt-2 text-sm leading-relaxed text-muted">{c.text}</p></div>
                <div>
                  <p className="flex items-baseline justify-between gap-4">
                    <span className="text-sm font-medium">Requests a second</span>
                    <span className="font-serif text-3xl leading-none">{c.label}</span>
                  </p>
                  <div className="relative mt-3 h-2 overflow-hidden rounded-full bg-line" aria-hidden>
                    <div className="absolute inset-y-0 left-0 bg-accent opacity-40" style={{ width: `${(c.upTo / HIGHEST) * 100}%` }} />
                    <div className="absolute inset-y-0 left-0 bg-accent" style={{ width: `${(c.from / HIGHEST) * 100}%` }} />
                  </div>
                </div>
              </li>
            ))}
          </ul>
          <p className="mb-16 mt-5 max-w-2xl text-sm leading-relaxed text-muted">
            Measured with k6 on a cloud test machine on 23 December 2026. The API was limited to the size of the free server, with PostgreSQL and Redis
            beside it. Results at this size vary between runs, so the lighter part of the bar shows the range.
          </p>
          <Points items={CACHE_NOTES} />
          <div className="mt-10"><Out href={source("loadtest/README.md")}>See every result and how to repeat it</Out></div>
          <h3 className="mt-20 font-serif text-3xl">Database indexes</h3>
          <p className="mt-4 max-w-2xl text-sm leading-relaxed text-muted">{INDEXES}</p>
          <div className="mt-6"><Out href={source("docs/indexing.md")}>See the index tests</Out></div>
        </Section>

        <Section id="terraform">
          <SectionHead eyebrow="Terraform, on a stand-in for AWS" title="The cloud queue as code" />
          <Points items={TERRAFORM} />
          <div className="mt-10"><Out href={source("infra/terraform/README.md")}>Read the Terraform code</Out></div>
        </Section>

        <Section id="where">
          <SectionHead eyebrow="One codebase, three setups" title="What runs where" />
          <table className="block w-full text-left text-sm md:table md:table-fixed">
            <thead className="sr-only md:not-sr-only md:table-header-group">
              <tr><th scope="col" className="w-[16%] pb-4"><span className="sr-only">Part</span></th>
                {PLACES.map((p) => <th key={p} scope="col" className="pb-4 pr-6 font-serif text-2xl font-normal">{p}</th>)}</tr>
            </thead>
            <tbody className="block md:table-row-group">
              {WHERE.map((row) => (
                <tr key={row.part} className="block border-t border-line py-5 md:table-row md:py-0">
                  <th scope="row" className="block pb-2 font-medium md:table-cell md:py-4 md:pr-6">{row.part}</th>
                  {row.in.map((v, i) => (
                    <td key={PLACES[i]} className="grid grid-cols-[8.5rem_1fr] gap-3 py-1 text-muted md:table-cell md:py-4 md:pr-6">
                      <span className="md:hidden" aria-hidden>{PLACES[i]}</span><span className="text-ink md:text-inherit">{v}</span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-8 max-w-2xl text-sm leading-relaxed text-muted">
            The API reads its queue and database addresses from the environment, so moving from the PostgreSQL queue to SQS is a setting, not a code change.
          </p>
        </Section>

        <Section id="cost">
          <SectionHead eyebrow="Monthly bill" title="Why it costs $0" />
          <ul>
            {COSTS.map((c) => (
              <li key={c.name} className="grid gap-x-8 gap-y-2 border-t border-line py-6 md:grid-cols-[1fr_1.1fr_2fr] md:items-baseline">
                <div><h3 className="font-serif text-2xl leading-tight">{c.name}</h3><p className="text-sm text-muted">{c.job}</p></div>
                <p className="text-sm font-medium">{c.limit}</p>
                <p className="text-sm leading-relaxed text-muted">{c.fit}</p>
              </li>
            ))}
          </ul>
          <p className="border-t border-line pt-6 text-sm leading-relaxed text-muted">
            The same design on AWS would cost about $246 a month at list prices, and $73 of that is Kubernetes before any server runs. That is why Kubernetes stays on the laptop.
          </p>
          <div className="mt-6"><Out href={source("docs/cost.md")}>See the full estimate</Out></div>

          <h3 className="mb-8 mt-20 font-serif text-3xl">What free leaves out</h3>
          <Points items={LIMITS} />
        </Section>
      </main>
      <Footer />
    </>
  );
}
