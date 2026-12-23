"""Pydantic request/response models. Field names match mounttrave-web/lib/types.ts exactly."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Difficulty = Literal["Easy", "Easy–Moderate", "Moderate", "Moderate–Challenging", "Challenging"]
Season = Literal["Winter", "Summer", "Monsoon"]
BookingStatus = Literal["PENDING", "CONFIRMED", "CANCELLED"]


class Photo(BaseModel):
    src: str
    alt: str
    credit: str | None = None


class DestinationOut(BaseModel):
    slug: str
    name: str
    region: str
    tagline: str
    summary: str
    best_season: str
    peak_months: list[int]
    base_altitude_m: int
    max_altitude_m: int
    from_price: int
    journey_count: int
    photo: Photo


class ExperienceOut(BaseModel):
    slug: str
    title: str
    blurb: str
    photo: Photo


class DepartureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    date: date
    seats_total: int
    seats_left: int


class ItineraryDay(BaseModel):
    day: int
    title: str
    alt: int
    detail: str = ""


class Effort(BaseModel):
    """Difficulty breakdown, each scored 1 (gentle) to 5 (severe)."""
    fitness: int = Field(ge=1, le=5)
    terrain: int = Field(ge=1, le=5)
    altitude: int = Field(ge=1, le=5)
    cold: int = Field(ge=1, le=5)
    note: str


class PackingGroup(BaseModel):
    group: str
    items: list[str]


class JourneySummaryOut(BaseModel):
    slug: str
    name: str
    destination: str
    destination_name: str
    region: str
    kind: str
    difficulty: Difficulty
    days: int
    max_altitude_m: int
    price: int
    currency: str
    rating: float
    reviews: int
    summary: str
    photo: Photo
    tagline: str
    duration_label: str | None
    best_season: str
    seasons: list[Season]
    departures: list[DepartureOut]
    next_departure: DepartureOut | None


class JourneyDetailOut(JourneySummaryOut):
    group_size: int
    highlights: list[str]
    includes: list[str]
    excludes: list[str]
    packing: list[PackingGroup]
    effort: Effort | None
    distance_km: int | None
    itinerary: list[ItineraryDay]


class JourneyPage(BaseModel):
    items: list[JourneySummaryOut]
    total: int


class AvailabilityOut(BaseModel):
    slug: str
    departures: list[DepartureOut]
    checked_at: datetime


class AddonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    slug: str
    name: str
    blurb: str
    price: int
    unit: Literal["guest", "guest_day"]


class BookedAddon(BaseModel):
    slug: str
    name: str
    amount: int


class BookingCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    journey_slug: str = Field(min_length=1, max_length=64)
    departure_id: str = Field(min_length=1, max_length=100)
    guests: int = Field(ge=1, le=8)
    lead_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(pattern=r"^[+\d][\d\s-]{7,30}$")
    addons: list[str] = Field(default_factory=list, max_length=10)  # slugs from GET /addons

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()

    @field_validator("addons")
    @classmethod
    def _unique_sorted(cls, v: list[str]) -> list[str]:
        return sorted(set(v))  # order and duplicates must not change the price or the idempotency hash


class BookingCancel(BaseModel):
    email: EmailStr


class BookingOut(BaseModel):
    id: str
    journey_slug: str
    journey_name: str
    departure_id: str
    departure_date: date
    guests: int
    lead_name: str
    email: str
    phone: str
    addons: list[BookedAddon] = []
    subtotal: int
    tax: int
    total: int
    currency: str
    status: BookingStatus
    created_at: datetime
    confirmed_at: datetime | None = None


HealthState = Literal["ok", "degraded", "down", "unknown"]


class ApiHealth(BaseModel):
    status: HealthState


class DatabaseHealth(ApiHealth):
    latency_ms: float | None


class QueueHealth(ApiHealth):
    backend: Literal["sqs", "postgres"]
    waiting: int | None
    dead: int | None
    oldest_waiting_s: float | None


class WorkerHealth(ApiHealth):
    state: Literal["starting", "polling", "idle", "failing", "stopped", "separate"]


class ComponentHealth(BaseModel):
    api: ApiHealth
    database: DatabaseHealth
    queue: QueueHealth
    worker: WorkerHealth


class RequestStatsOut(BaseModel):
    """The most recent requests since the process started, health probes excluded."""
    count: int
    errors: int
    p50_ms: float | None
    p95_ms: float | None


class ConfirmationOut(BaseModel):
    """Booking created -> confirmed by the worker, last 30 days."""
    count: int
    p50_s: float | None
    p95_s: float | None


class CacheOut(BaseModel):
    """Redis is optional, so its state never changes the overall status. Counts are since the process started."""
    state: Literal["off", "ok", "down"]
    hits: int
    misses: int


class StatusOut(BaseModel):
    status: Literal["ok", "degraded", "down"]
    checked_at: datetime
    started_at: datetime
    environment: str
    commit: str | None
    components: ComponentHealth
    requests: RequestStatsOut
    confirmation: ConfirmationOut | None
    cache: CacheOut
