"""Steady traffic through Traefik. A canary with no visitors has no metrics to be judged on."""
import os
import threading
import time
import urllib.error
import urllib.request

BASE = os.environ["TARGET"]
RPS = float(os.environ["RPS"])
PATHS = ["/api/v1/treks", "/api/v1/journeys", "/api/v1/destinations", "/api/v1/experiences", "/api/v1/addons"]
WORKERS = 10


def run(i: int) -> None:
    time.sleep(i / RPS)
    n = i
    while True:
        start = time.monotonic()
        try:
            urllib.request.urlopen(BASE + PATHS[n % len(PATHS)], timeout=5).read()
        except (urllib.error.URLError, OSError):
            pass  # errors are counted by Traefik, not here
        n += 1
        time.sleep(max(0, WORKERS / RPS - (time.monotonic() - start)))


for i in range(WORKERS):
    threading.Thread(target=run, args=(i,), daemon=True).start()
threading.Event().wait()
