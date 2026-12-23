"""Lab only: wraps the real API and breaks some requests, so that the canary has something to catch.

Health probes are left alone on purpose. The bad version looks "Ready" to Kubernetes, and only
the metrics show that users are getting errors.
"""
import asyncio
import os
import random

from app.main import app as real_app

FAILURE_RATE = float(os.environ.get("CHAOS_FAILURE_RATE", "0"))
LATENCY_S = float(os.environ.get("CHAOS_LATENCY_MS", "0")) / 1000


async def app(scope, receive, send):
    if scope["type"] == "http" and scope["path"].startswith("/api/"):
        await asyncio.sleep(LATENCY_S)
        if random.random() < FAILURE_RATE:
            await send({"type": "http.response.start", "status": 500,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": b'{"detail":"injected failure (lab)"}'})
            return
    await real_app(scope, receive, send)
