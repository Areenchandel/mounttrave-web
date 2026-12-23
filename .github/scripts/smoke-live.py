"""Runs inside the api container (see smoke-api.sh): books a trip and follows it over /ws/treks only.

The worker is another container, so CONFIRMED can only arrive here through Redis Pub/Sub.
"""
import asyncio
import json
import sys
import urllib.request
import uuid

import websockets

slug, departure = sys.argv[1:]


def book() -> str:
    body = {"journey_slug": slug, "departure_id": departure, "guests": 1, "lead_name": "CI Smoke",
            "email": "ci@example.com", "phone": "+91 98765 43210"}
    request = urllib.request.Request("http://localhost:8000/api/v1/bookings", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Idempotency-Key": uuid.uuid4().hex})
    with urllib.request.urlopen(request, timeout=20) as r:
        return json.load(r)["id"]


async def main() -> None:
    async with asyncio.timeout(40), websockets.connect("ws://localhost:8000/ws/treks", origin="http://localhost:3000") as ws:
        booking = await asyncio.to_thread(book)
        await ws.send(json.dumps({"type": "watch", "booking_id": booking}))
        seen = []
        while "CONFIRMED" not in seen:
            news = json.loads(await ws.recv())
            if news["type"] == "seats" and news["departure_id"] == departure:
                seen.append(f"{news['seats_left']} seats left")
            elif news["type"] == "booking":
                seen.append(news["status"])
    print("Live updates:", " -> ".join(seen))
    if not any("seats left" in s for s in seen):
        sys.exit("no seat update arrived")


asyncio.run(main())
