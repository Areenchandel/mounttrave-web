"""Relational schema. Seat counts live on `departures` and are only changed under a row lock."""
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, Uuid, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import demo
from app.db import Base


class Destination(Base):
    __tablename__ = "destinations"

    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    region: Mapped[str] = mapped_column(String(120))
    tagline: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    best_season: Mapped[str] = mapped_column(String(60))
    peak_months: Mapped[list[int]] = mapped_column(JSONB, default=list)
    base_altitude_m: Mapped[int] = mapped_column(Integer)
    max_altitude_m: Mapped[int] = mapped_column(Integer)
    photo: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Featured destinations are the ones GET /destinations returns; the others only group journeys.
    featured: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))

    journeys: Mapped[list["Journey"]] = relationship(back_populates="destination")


class Experience(Base):
    __tablename__ = "experiences"

    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    blurb: Mapped[str] = mapped_column(Text)
    photo: Mapped[dict[str, Any]] = mapped_column(JSONB)
    position: Mapped[int] = mapped_column(Integer, default=0)


class Journey(Base):
    __tablename__ = "journeys"
    # Filters on region (through its destinations) and difficulty. See docs/indexing.md for why season isn't here.
    __table_args__ = (Index("ix_journeys_destination_difficulty", "destination_slug", "difficulty"),)

    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    destination_slug: Mapped[str] = mapped_column(ForeignKey("destinations.slug"))
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(40))
    difficulty: Mapped[str] = mapped_column(String(20))
    days: Mapped[int] = mapped_column(Integer)
    max_altitude_m: Mapped[int] = mapped_column(Integer)
    price: Mapped[int] = mapped_column(Integer)  # whole rupees
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    rating: Mapped[float] = mapped_column(Numeric(2, 1))
    reviews: Mapped[int] = mapped_column(Integer, default=0)
    group_size: Mapped[int] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(Text)
    photo: Mapped[dict[str, Any]] = mapped_column(JSONB)
    highlights: Mapped[list[str]] = mapped_column(JSONB, default=list)
    includes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    itinerary: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    tagline: Mapped[str] = mapped_column(String(80), default="", server_default="")
    duration_label: Mapped[str | None] = mapped_column(String(20))  # "2–3" when `days` is a maximum
    best_season: Mapped[str] = mapped_column(String(60), default="", server_default="")
    seasons: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'"))
    distance_km: Mapped[int | None] = mapped_column(Integer)
    effort: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'"))
    excludes: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'"))
    packing: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'"))

    # Set when an admin creates or changes the trek. The seed, which runs at every start, then leaves it alone.
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    destination: Mapped[Destination] = relationship(back_populates="journeys", lazy="joined")
    departures: Mapped[list["Departure"]] = relationship(
        back_populates="journey", order_by="Departure.date", lazy="selectin"
    )


class Departure(Base):
    __tablename__ = "departures"
    __table_args__ = (
        CheckConstraint("seats_left >= 0", name="ck_departures_seats_left_nonneg"),
        CheckConstraint("seats_left <= seats_total", name="ck_departures_seats_left_le_total"),
    )

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    journey_slug: Mapped[str] = mapped_column(ForeignKey("journeys.slug"), index=True)
    date: Mapped[date] = mapped_column(Date)
    seats_total: Mapped[int] = mapped_column(Integer)
    seats_left: Mapped[int] = mapped_column(Integer)
    # +1 with every seat change, under the row lock, so live updates that arrive out of order can be told apart.
    seats_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    journey: Mapped[Journey] = relationship(back_populates="departures")


class Addon(Base):
    """Optional extras. `unit` says what the price is multiplied by."""

    __tablename__ = "addons"
    __table_args__ = (
        CheckConstraint("unit IN ('guest','guest_day')", name="ck_addons_unit"),
        CheckConstraint("price >= 0", name="ck_addons_price_nonneg"),
    )

    slug: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    blurb: Mapped[str] = mapped_column(String(200))
    price: Mapped[int] = mapped_column(Integer)  # whole rupees
    unit: Mapped[str] = mapped_column(String(16))
    position: Mapped[int] = mapped_column(Integer, default=0)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('USER','ADMIN')", name="ck_users_role"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True)  # always lower case
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str | None] = mapped_column(String(255))   # null: logs in with Google only
    google_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    role: Mapped[str] = mapped_column(String(16), default="USER", server_default="USER")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @property
    def is_demo(self) -> bool:
        return self.email in (demo.USER_EMAIL, demo.ADMIN_EMAIL)


class RefreshToken(Base):
    """One row per refresh token, stored as a hash. Tokens that replaced each other share a `family_id`."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("guests BETWEEN 1 AND 8", name="ck_bookings_guests"),
        CheckConstraint("status IN ('PENDING','CONFIRMED','CANCELLED')", name="ck_bookings_status"),
        Index("ix_bookings_status_created", "status", "created_at"),
        Index("ix_bookings_user_created", "user_id", "created_at"),  # "my bookings", newest first
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))  # null = guest
    journey_slug: Mapped[str] = mapped_column(ForeignKey("journeys.slug"))
    departure_id: Mapped[str] = mapped_column(ForeignKey("departures.id"), index=True)
    guests: Mapped[int] = mapped_column(Integer)
    lead_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), index=True)
    phone: Mapped[str] = mapped_column(String(32))
    # Price snapshot, so later price changes never alter an existing booking: [{slug, name, amount}]
    addons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'"))
    subtotal: Mapped[int] = mapped_column(Integer)
    tax: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    journey: Mapped[Journey] = relationship(lazy="joined")
    departure: Mapped[Departure] = relationship(lazy="joined")


class IdempotencyKey(Base):
    """One row per Idempotency-Key. Written in the same transaction as the booking it produced."""

    __tablename__ = "idempotency_keys"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Job(Base):
    """Queue table for QUEUE_BACKEND=postgres (doubles as a transactional outbox)."""

    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_ready", "run_after", postgresql_where=text("status = 'queued'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    topic: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued | dead
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
