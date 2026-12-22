"use client";

import { useEffect, useRef, useState } from "react";
import type { Photo as PhotoT } from "@/lib/types";

const WIDTHS = [480, 800, 1200, 1600, 2400];

/** Builds a responsive srcset for Unsplash (imgix) URLs; other CDNs get the plain src. */
function srcSetFor(src: string) {
  if (!src.includes("images.unsplash.com")) return undefined;
  return WIDTHS.map((w) => `${src.replace(/([?&])w=\d+/, `$1w=${w}`)} ${w}w`).join(", ");
}

interface Props {
  photo: PhotoT;
  sizes?: string;
  priority?: boolean;
  className?: string;
  imgClassName?: string;
}

/**
 * Responsive, lazy-loaded photo with a soft fade-in. If the image can't load
 * (offline, blocked CDN) it shows a toned contour panel instead of a broken icon.
 */
export function Photo({ photo, sizes = "100vw", priority, className = "", imgClassName = "" }: Props) {
  const [state, setState] = useState<"loading" | "ok" | "failed">("loading");
  const ref = useRef<HTMLImageElement>(null);

  useEffect(() => {
    const img = ref.current;
    if (img?.complete) setState(img.naturalWidth ? "ok" : "failed");
  }, []);

  return (
    <div className={`relative overflow-hidden bg-raised ${className}`}>
      {state === "failed" ? (
        <div role="img" aria-label={photo.alt} className="absolute inset-0 bg-[color-mix(in_srgb,var(--accent)_14%,var(--raised))]">
          <svg className="absolute inset-0 h-full w-full" preserveAspectRatio="xMidYMid slice" viewBox="0 0 400 300" aria-hidden>
            {Array.from({ length: 9 }, (_, i) => (
              <ellipse key={i} cx="280" cy="90" rx={30 + i * 28} ry={20 + i * 20} fill="none" stroke="var(--contour)" strokeWidth="1"
                transform={`rotate(${-12 + i * 2} 280 90)`} />
            ))}
          </svg>
        </div>
      ) : (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          ref={ref}
          src={photo.src}
          srcSet={srcSetFor(photo.src)}
          sizes={sizes}
          alt={photo.alt}
          loading={priority ? "eager" : "lazy"}
          fetchPriority={priority ? "high" : "auto"}
          decoding="async"
          onLoad={() => setState("ok")}
          onError={() => setState("failed")}
          className={`h-full w-full object-cover transition-[opacity,transform] duration-[900ms] ease-out ${state === "ok" ? "opacity-100" : "opacity-0"} ${imgClassName}`}
        />
      )}
    </div>
  );
}
