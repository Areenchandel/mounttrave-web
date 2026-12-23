"""Give a registered account the ADMIN role, or take it away: `python -m app.make_admin you@example.com [--remove]`.

There is no default admin and no endpoint for this: it needs access to the database. Without a shell on the
server (Render free), run this in the database's SQL editor instead:

    UPDATE users SET role = 'ADMIN' WHERE email = 'you@example.com';
"""
import argparse
import sys

from sqlalchemy import update

from app.db import SessionLocal
from app.models import User


def set_role(email: str, role: str) -> bool:
    with SessionLocal.begin() as db:
        return db.execute(update(User).where(User.email == email.strip().lower()).values(role=role)).rowcount == 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Make a registered account an admin.")
    p.add_argument("email")
    p.add_argument("--remove", action="store_true", help="make the account a normal user again")
    args = p.parse_args()
    role = "USER" if args.remove else "ADMIN"
    if not set_role(args.email, role):
        sys.exit("No account has this email. Register it first (POST /api/auth/register).")
    print(f"{args.email} is now {role}")
