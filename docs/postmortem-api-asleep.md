# Postmortem: the API was asleep for its first health check

| | |
|---|---|
| **Date** | 23 December 2026, 3:24 pm IST |
| **Length** | 306 seconds of downtime recorded. Checks run every 5 minutes, so the real length is not exact; the API took over 3 minutes to wake |
| **Effect** | No live seats, prices or bookings. The site still opened, with its built-in copy of the treks |
| **Guests affected** | None known. The site had gone live that day |
| **Found by** | UptimeRobot, on its first check |

## Summary
The API runs on Render's free plan, which stops a service after 15 minutes without visitors. The next visitor has to wait while it starts again.
Render's documentation says about one minute. Ours took more than three, and answered `502` until then.

## Timeline (IST)
| Time | What happened |
|---|---|
| Before 3:23 pm | Nobody uses the API for 15 minutes. Render stops it |
| 3:23 pm | UptimeRobot is switched on |
| 3:24 pm | Its first check gets `502 Bad Gateway`, and the incident opens. The request also wakes the API |
| over 3 minutes later | The API answers again |
| about 3:29 pm | The next check passes, and the incident closes at 306 seconds |
| later that day | `/status` goes live and shows the incident |

## Why it happened
1. Why was the API down? Render had stopped it.
2. Why? It had no visitors for 15 minutes, and the free plan stops idle services.
3. Why was that a surprise? The sleep was known, and the site was built to cope with it, but the wake-up time had never been measured.
4. Why did it take three times longer than Render says? **Not proven.** The container also updates the database and loads the trek data before it
   starts answering, on a tenth of a CPU. That is the likely reason, but the steps were not timed.

## What worked, and what didn't
- **Worked:** the page never depended on the API to open, and the outside monitor saw what the API could not report about itself.
- **Didn't:** the site retries a booking for about 50 seconds. A wake-up of over three minutes is longer, so a guest booking at that moment would have seen an error.
  The retry can't create a double booking, because it sends the same key.

## What changed
| Action | State |
|---|---|
| UptimeRobot calls `/healthz` every 5 minutes, so the API doesn't reach 15 idle minutes | Done. At 8:49 pm the same process had been running since the 4:04 pm deploy, 4 h 45 min |
| That check never touches the database, so Neon can still sleep and stay within its free hours | Done |
| Show uptime, incidents and the error budget publicly | Done: [status page](https://mounttrave-web.vercel.app/status/) |
| Time the start-up steps, to prove or reject the likely reason above | Open |
| Make the booking retry last longer than the slowest wake-up | Open |

## Against the target
The target is 99.5 % uptime over 30 days, which allows 3 h 36 min of downtime. This incident used 5 min 6 s of it, or 2.4 %.

## Lesson
Knowing that a limit exists is not the same as measuring it. The keep-alive check also has its own limit: it uses 744 of Render's 750 free hours
in a 31-day month, so a second always-on service would not fit. The real fix is a paid server that never sleeps.
