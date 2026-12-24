"use client";

import { useEffect, useRef, useState } from "react";

// Public, not a secret. Without it the button is not shown and email login works as usual.
export const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID ?? "";

interface GoogleId {
  initialize(options: { client_id: string; callback: (answer: { credential: string }) => void }): void;
  renderButton(parent: HTMLElement, options: Record<string, string | number>): void;
}
const google = () => (window as { google?: { accounts?: { id?: GoogleId } } }).google?.accounts?.id;

/** Google's own button. It hands over a signed token, which the API checks. */
export function GoogleButton({ onCredential }: { onCredential: (credential: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const callback = useRef(onCredential);
  const [ready, setReady] = useState(false);
  useEffect(() => { callback.current = onCredential; });

  useEffect(() => {
    const show = () => {
      const id = google();
      if (!id || !box.current) return;
      id.initialize({ client_id: GOOGLE_CLIENT_ID, callback: (answer) => callback.current(answer.credential) });
      id.renderButton(box.current, { theme: "outline", size: "large", shape: "pill", text: "continue_with", width: Math.min(box.current.clientWidth, 400) });
      setReady(true);
    };
    if (google()) return show();
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.onload = show;
    document.head.append(script);
    return () => { script.onload = null; };
  }, []);

  return (
    <div className="mt-5">
      {ready && <p className="mb-5 flex items-center gap-4 text-xs text-muted before:h-px before:flex-1 before:bg-line after:h-px after:flex-1 after:bg-line">or</p>}
      {/* Google's frame is light: without this it gets white corners in the dark theme. */}
      <div ref={box} className="flex justify-center" style={{ colorScheme: "light" }} />
    </div>
  );
}
