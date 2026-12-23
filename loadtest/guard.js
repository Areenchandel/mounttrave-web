// The live site runs on free plans, so these tests refuse to run against it.
export const HOST = __ENV.BASE || "http://api:8000";
if (/onrender\.com|vercel\.app/.test(HOST)) throw new Error("Don't load test the live site. Run this against docker compose.");
export const BASE = `${HOST}/api/v1`;
