import type { NextConfig } from "next";

// Vercel (default): a normal Next.js build, nothing read from the local file system at runtime.
// STATIC_EXPORT=true: writes plain files to ./out for the nginx Dockerfile or any static host.
const staticExport = process.env.STATIC_EXPORT === "true";

const nextConfig: NextConfig = {
  // A static export has no server, so .ts route handlers (app/api/*/route.ts) are left out of it;
  // pages and layouts are .tsx. /status then says that uptime history isn't available.
  ...(staticExport ? { output: "export" as const, pageExtensions: ["tsx"] } : {}),
  trailingSlash: true,
  reactStrictMode: true,
  images: {
    // Photo.tsx already asks Unsplash's CDN for the right width (srcset), so Next's optimiser
    // is skipped: no Vercel image quota used, and the static export works too.
    unoptimized: true,
    remotePatterns: [{ protocol: "https", hostname: "images.unsplash.com" }],
  },
  // Optional: serve /_next assets from a separate CDN path or host.
  assetPrefix: process.env.ASSET_PREFIX || undefined,
};

export default nextConfig;
