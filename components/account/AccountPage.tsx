"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Footer } from "@/components/layout/Footer";
import { Wordmark } from "@/components/layout/Navbar";
import { UserMenu } from "@/components/layout/UserMenu";
import { ThemeSwitcher } from "@/components/ui/ThemeSwitcher";
import { useUser } from "@/lib/auth";
import type { User } from "@/lib/types";

/** Frame of the pages that need a login. Without one it opens /login and comes back afterwards. */
export function AccountPage({ title, sub, children }: { title: string; sub: string; children: (user: User) => ReactNode }) {
  const user = useUser();
  const router = useRouter();
  const path = usePathname();
  useEffect(() => { if (user === null) router.replace(`/login/?next=${path}`); }, [user, router, path]);

  return (
    <>
      <header className="container-x flex h-20 items-center justify-between gap-4">
        <Link href="/" aria-label="MountTrave home"><Wordmark /></Link>
        <div className="flex items-center gap-2 sm:gap-4">
          <Link href="/" className="hidden items-center gap-2 text-sm text-muted transition hover:text-ink md:flex"><ArrowLeft className="h-4 w-4" />Back to the site</Link>
          <div className="hidden sm:block"><ThemeSwitcher /></div>
          <UserMenu />
        </div>
      </header>
      <main className="container-x min-h-[60svh] pb-24">
        <h1 className="pt-12 font-serif text-[clamp(2.8rem,7vw,5rem)] leading-none tracking-[-0.01em] sm:pt-20">{title}</h1>
        <p className="mb-12 mt-5 max-w-xl leading-relaxed text-muted">{sub}</p>
        {user && children(user)}
      </main>
      <Footer />
    </>
  );
}
