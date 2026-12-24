"""Two public demo accounts, so a visitor can try both roles with one click on /login.

Their password is in this public repository on purpose, so what they can do is limited instead:
* The demo admin sees the Admin Panel and can change seats, but always leaves 1 to 20 seats free. It can't change
  treks or prices, and can't open other people's bookings.
* Everyone shares these accounts, so their bookings carry sample contact details, never a real person's.
* Only the newest 3 demo bookings stay active. Older ones are cancelled, which gives their seats back.
"""
PASSWORD = "mounttrave-demo"   # also in lib/api.ts, for the Quick Fill buttons
USER_EMAIL = "demo.user@example.com"
ADMIN_EMAIL = "demo.admin@example.com"
ACCOUNTS = [
    {"name": "Demo User", "email": USER_EMAIL, "role": "USER"},
    {"name": "Demo Admin", "email": ADMIN_EMAIL, "role": "ADMIN"},
]
CONTACT = {"lead_name": "Demo Trekker", "email": USER_EMAIL, "phone": "+91 90000 00000"}
MAX_SEATS_LEFT = 20
MAX_BOOKINGS = 3
