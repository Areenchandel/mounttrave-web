"use client";

import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, Eye, EyeOff, Loader2, Mountain, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type InputHTMLAttributes } from "react";
import { Wordmark } from "@/components/layout/Navbar";
import { Photo } from "@/components/ui/Photo";
import { Button } from "@/components/ui/primitives";
import { ThemeSwitcher } from "@/components/ui/ThemeSwitcher";
import { api, ApiError, DEMO, USE_MOCK } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { PHOTOS } from "@/lib/mock-data";
import { GOOGLE_CLIENT_ID, GoogleButton } from "./GoogleButton";

type Mode = "login" | "signup";
type Errors = Partial<Record<"name" | "email" | "password" | "form", string>>;

const withGoogle = !!GOOGLE_CLIENT_ID && !USE_MOCK;
const MIN_PASSWORD = 10; // same rules as the API

function check(mode: Mode, name: string, email: string, password: string): Errors {
  const e: Errors = {};
  if (mode === "signup" && name.trim().length < 2) e.name = "Enter your name";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) e.email = email ? "That doesn't look like an email address" : "Enter your email";
  if (!password) e.password = "Enter your password";
  else if (mode === "signup" && password.length < MIN_PASSWORD) e.password = `Use at least ${MIN_PASSWORD} characters`;
  else if (mode === "signup" && new TextEncoder().encode(password).length > 72) e.password = "Use 72 characters or fewer";
  return e;
}

/** Where to go after logging in: only pages of this site that ask for a login, never an address from outside. */
function nextPage() {
  const next = new URLSearchParams(window.location.search).get("next") ?? "";
  return /^\/(bookings\/|admin\/|\?book=[a-z0-9-]+)$/.test(next) ? next : "/";
}

function Field({ id, label, error, children, ...rest }: InputHTMLAttributes<HTMLInputElement> & { id: string; label: string; error?: string }) {
  return (
    <div>
      <label htmlFor={id} className="mb-2 block text-sm font-medium">{label}</label>
      <div className="relative">
        <input
          id={id} aria-invalid={!!error} aria-describedby={error ? `${id}-error` : undefined}
          className={`h-12 w-full rounded-xl border bg-surface px-4 text-base text-ink placeholder:text-faint transition focus:border-ink focus:outline-none ${error ? "border-warning" : "border-line"} ${children ? "pr-12" : ""}`}
          {...rest}
        />
        {children}
      </div>
      {error && <p id={`${id}-error`} className="mt-2 text-sm text-warning">{error}</p>}
    </div>
  );
}

/** Login and sign up in one screen. /login and /signup only decide which one shows first. */
export function AuthPage({ initial }: { initial: Mode }) {
  const router = useRouter();
  const user = useUser();
  const [mode, setMode] = useState<Mode>(initial);
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [slow, setSlow] = useState(false);
  const signup = mode === "signup";

  useEffect(() => { if (user) router.replace(nextPage()); }, [user, router]);

  // The free server sleeps when nobody uses it. Say so when an answer takes long.
  useEffect(() => {
    if (!busy) return setSlow(false);
    const t = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(t);
  }, [busy]);

  const toggle = () => {
    const next = signup ? "login" : "signup";
    setMode(next); setErrors({});
    document.title = `${next === "login" ? "Log in" : "Sign up"} · MountTrave`;
    window.history.replaceState(null, "", `/${next}/${window.location.search}`);
  };

  const edit = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => {
    setForm({ ...form, [key]: e.target.value });
    setErrors({ ...errors, [key]: undefined, form: undefined });
  };

  const submit = async (as: Mode, { name, email, password }: typeof form) => {
    const found = check(as, name, email, password);
    setErrors(found);
    const first = Object.keys(found)[0];
    if (first) return document.getElementById(first)?.focus();
    await enter(() => (as === "signup" ? api.register(name.trim(), email.trim(), password) : api.login(email.trim(), password)), as);
  };

  const enter = async (send: () => Promise<unknown>, as?: Mode) => {
    setBusy(true); setErrors({});
    try {
      await send();
      // The effect above opens the next page, and the button keeps its spinner until then.
    } catch (err) {
      const { status, message } = err as ApiError;
      setErrors(as === "signup" && status === 409 ? { email: `${message}. Log in instead?` }
        : { form: as === "login" && status === 401 && withGoogle ? `${message}. If you signed up with Google, use the Google button.` : message });
      setBusy(false);
    }
  };

  const demo = (who: keyof typeof DEMO) => {
    const filled = { name: "", ...DEMO[who] };
    setMode("login"); setForm(filled);
    void submit("login", filled);
  };

  return (
    <div className="grid min-h-svh lg:grid-cols-2">
      <aside className="relative h-52 overflow-hidden text-white sm:h-64 lg:sticky lg:top-0 lg:h-svh">
        <Photo photo={PHOTOS.login} priority sizes="(min-width: 1024px) 50vw, 100vw" className="h-full w-full" />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,rgb(0_0_0/.4)_0%,transparent_35%,transparent_50%,rgb(0_0_0/.65)_100%)]" />
        <Link href="/" aria-label="MountTrave home" className="absolute left-5 top-5 sm:left-8 lg:left-12 lg:top-10"><Wordmark /></Link>
        <p className="absolute inset-x-5 bottom-5 max-w-md font-serif text-3xl leading-[1.02] tracking-[-0.01em] sm:inset-x-8 lg:inset-x-12 lg:bottom-12 lg:text-6xl">
          The mountains <em className="text-white/85">are waiting.</em>
        </p>
      </aside>

      <main className="flex flex-col px-5 py-6 sm:px-8 lg:px-12 lg:py-10">
        <div className="flex items-center justify-between">
          <Link href="/" className="inline-flex items-center gap-2 text-sm text-muted transition hover:text-ink"><ArrowLeft className="h-4 w-4" />Back to the site</Link>
          <ThemeSwitcher />
        </div>

        <div className="mx-auto my-auto w-full max-w-sm py-10">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={mode} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.18 }}>
              <h1 className="font-serif text-5xl leading-none tracking-[-0.01em]">{signup ? "Create your account" : "Welcome back"}</h1>
              <p className="mt-4 text-sm leading-relaxed text-muted">{signup ? "Book a trek and keep all your trips in one place." : "Log in to book a trek and see your trips."}</p>
            </motion.div>
          </AnimatePresence>

          <form noValidate onSubmit={(e) => { e.preventDefault(); if (!busy) void submit(mode, form); }} className="mt-8">
            <fieldset disabled={busy} className="grid gap-5">
              <AnimatePresence initial={false}>
                {signup && (
                  <motion.div key="name" initial={{ height: 0, opacity: 0, marginBottom: -20 }} animate={{ height: "auto", opacity: 1, marginBottom: 0 }} exit={{ height: 0, opacity: 0, marginBottom: -20 }} transition={{ duration: 0.25 }}>
                    <Field id="name" label="Full name" autoComplete="name" value={form.name} onChange={edit("name")} error={errors.name} />
                  </motion.div>
                )}
              </AnimatePresence>
              <Field id="email" label="Email" type="email" autoComplete="email" placeholder="you@example.com" value={form.email} onChange={edit("email")} error={errors.email} />
              <Field id="password" label="Password" type={show ? "text" : "password"} autoComplete={signup ? "new-password" : "current-password"}
                placeholder={signup ? `At least ${MIN_PASSWORD} characters` : ""} value={form.password} onChange={edit("password")} error={errors.password}>
                <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"}
                  className="absolute inset-y-0 right-0 grid w-12 place-items-center text-muted transition hover:text-ink">
                  {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </Field>
              {errors.form && <p role="alert" className="text-sm text-warning">{errors.form}</p>}
              <Button type="submit" size="lg" className="w-full">
                {busy ? <><Loader2 className="h-4 w-4 animate-spin" />{signup ? "Creating your account" : "Logging in"}</> : signup ? "Sign up" : "Log in"}
              </Button>
              <p role="status" className="text-center text-sm text-muted empty:hidden">{slow ? "Waking the server up. The first visit can take a minute." : ""}</p>
            </fieldset>
          </form>

          {withGoogle && <GoogleButton onCredential={(credential) => { if (!busy) void enter(() => api.loginWithGoogle(credential)); }} />}

          <p className="mt-6 text-center text-sm text-muted">
            {signup ? "Already have an account?" : "New to MountTrave?"}{" "}
            <button onClick={toggle} disabled={busy} className="font-medium text-ink underline decoration-line-strong underline-offset-4 transition hover:decoration-current">{signup ? "Log in" : "Sign up"}</button>
          </p>

          {!signup && (
            <div className="mt-8 border-t border-line pt-6">
              <p className="text-center text-sm text-muted">Just looking around? Log in with one click.</p>
              <div className="mt-3 grid gap-2">
                <Button variant="secondary" disabled={busy} onClick={() => demo("user")}><UserRound className="h-4 w-4" />Quick Fill Demo User</Button>
                <Button variant="secondary" disabled={busy} onClick={() => demo("admin")}><Mountain className="h-4 w-4" />Quick Fill Demo Admin</Button>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
