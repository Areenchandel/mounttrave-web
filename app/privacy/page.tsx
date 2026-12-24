import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { Wordmark } from "@/components/layout/Navbar";

export const metadata: Metadata = {
  title: "Privacy · MountTrave",
  description: "What MountTrave stores when you create an account, log in with Google or book a trek.",
};

const SECTIONS = [
  { h: "What this site is", p: "MountTrave is a student portfolio project. Treks, prices and dates are sample data, and no payment is ever taken." },
  { h: "What is stored", p: "Your name, your email address and, if you choose one, your password as a one-way bcrypt hash. When you book, also the lead traveller's name, email and phone number, with the trek, date and number of guests." },
  { h: "Logging in with Google", p: "Google sends your name, email address and an account number that identifies you to this site. They are used only to create your account and log you in. The site never sees your Google password and cannot read your Gmail, Drive or contacts." },
  { h: "Where it is kept", p: "In a Postgres database at Neon. The website runs on Vercel and the API on Render, and both handle your requests. Your IP address is used for a short time to limit repeated requests. Your data is not sold and not used for advertising." },
  { h: "In your browser", p: "Your login, theme, wishlist and compare list are kept in this browser's local storage. Logging out removes the login." },
  { h: "Deleting your data", p: "Use the contact email that Google shows when you select the app name on its sign-in screen, or open an issue on GitHub. Issues are public, so please leave personal details out." },
];

export default function Page() {
  return (
    <main className="container-x py-8">
      <div className="flex items-center justify-between">
        <Link href="/" aria-label="MountTrave home"><Wordmark /></Link>
        <Link href="/" className="inline-flex items-center gap-2 text-sm text-muted transition hover:text-ink"><ArrowLeft className="h-4 w-4" />Back to the site</Link>
      </div>
      <div className="mx-auto max-w-2xl py-16">
        <h1 className="font-serif text-5xl leading-none tracking-[-0.01em]">Privacy</h1>
        <p className="mt-4 text-sm text-muted">Last updated 24 December 2026</p>
        {SECTIONS.map((s) => (
          <section key={s.h} className="mt-10">
            <h2 className="text-lg font-medium">{s.h}</h2>
            <p className="mt-3 leading-relaxed text-muted">{s.p}</p>
          </section>
        ))}
        <a href="https://github.com/Areenchandel/mounttrave-web/issues" target="_blank" rel="noreferrer"
          className="mt-4 inline-block font-medium underline decoration-line-strong underline-offset-4 transition hover:decoration-current">Open an issue on GitHub</a>
      </div>
    </main>
  );
}
