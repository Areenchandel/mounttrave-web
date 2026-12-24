"""Pydantic request/response models. Field names match mounttrave-web/lib/types.ts exactly."""
import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, AfterValidator, ConfigDict, EmailStr, Field, SecretStr, field_validator, model_validator
from pydantic_core import PydanticCustomError

from app.security import BCRYPT_MAX_BYTES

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
    seats_version: int   # goes up with every seat change; a live update with a lower one is old news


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


class BookingPage(BaseModel):
    items: list[BookingOut]
    total: int


# ---- accounts -------------------------------------------------------------
Role = Literal["USER", "ADMIN"]
LowerEmail = Annotated[EmailStr, AfterValidator(str.lower)]


def _password_length(v: SecretStr) -> SecretStr:
    if len(v) < 10 or len(v.get_secret_value().encode()) > BCRYPT_MAX_BYTES:
        raise PydanticCustomError("password_length", "Password must be 10 to 72 characters long")
    return v


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")   # a "role" in the body is an error, not a way to become admin
    name: Annotated[str, Field(min_length=2, max_length=120)]
    email: LowerEmail
    password: Annotated[SecretStr, AfterValidator(_password_length),
                        Field(json_schema_extra={"minLength": 10, "maxLength": 72})]

    @field_validator("name", mode="before")
    @classmethod
    def _trim(cls, v):
        return v.strip() if isinstance(v, str) else v


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: LowerEmail
    password: SecretStr = Field(min_length=1, max_length=128)


class GoogleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: SecretStr = Field(min_length=20, max_length=5000)   # the ID token from Google's button


class RefreshIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: SecretStr = Field(min_length=20, max_length=200)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    email: str
    role: Role
    is_demo: bool   # one of the shared accounts in app/demo.py


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int   # seconds until the access token ends
    user: UserOut


# ---- admin ----------------------------------------------------------------
def _photo_host(p: Photo) -> Photo:
    if not p.src.startswith("https://images.unsplash.com/"):
        raise ValueError("photo.src must start with https://images.unsplash.com/, the only photo host the site uses")
    return p


Slug = Annotated[str, Field(min_length=2, max_length=64, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Line = Annotated[str, Field(min_length=1, max_length=200)]
Lines = Annotated[list[Line], Field(max_length=40)]
Seats = Annotated[int, Field(ge=1, le=100)]


class _TrekFields(BaseModel):
    """What an admin may set. Rating and reviews are left out on purpose: they belong to guests."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class TrekUpdate(_TrekFields):
    """Send only what should change."""
    destination: Slug | None = None
    name: Annotated[str, Field(min_length=3, max_length=160)] | None = None
    kind: Annotated[str, Field(min_length=2, max_length=40)] | None = None
    difficulty: Difficulty | None = None
    days: Annotated[int, Field(ge=1, le=60)] | None = None
    max_altitude_m: Annotated[int, Field(ge=0, le=8849)] | None = None
    price: Annotated[int, Field(ge=1, le=10_000_000)] | None = None
    group_size: Annotated[int, Field(ge=1, le=100)] | None = None
    summary: Annotated[str, Field(min_length=10, max_length=2000)] | None = None
    photo: Annotated[Photo, AfterValidator(_photo_host)] | None = None
    tagline: Annotated[str, Field(max_length=80)] | None = None
    best_season: Annotated[str, Field(max_length=60)] | None = None
    seasons: Annotated[list[Season], Field(max_length=3)] | None = None
    highlights: Lines | None = None
    includes: Lines | None = None
    excludes: Lines | None = None
    packing: Annotated[list[PackingGroup], Field(max_length=20)] | None = None
    itinerary: Annotated[list[ItineraryDay], Field(max_length=60)] | None = None
    # The only ones that may be cleared with null:
    duration_label: Annotated[str, Field(max_length=20)] | None = None
    distance_km: Annotated[int, Field(ge=1, le=2000)] | None = None
    effort: Effort | None = None

    @model_validator(mode="after")
    def _something_to_change(self):
        if not self.model_fields_set:
            raise ValueError("Nothing to change")
        for name in self.model_fields_set - {"duration_label", "distance_km", "effort"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} can't be null")
        return self


class TrekCreate(TrekUpdate):
    slug: Slug
    destination: Slug
    name: Annotated[str, Field(min_length=3, max_length=160)]
    kind: Annotated[str, Field(min_length=2, max_length=40)] = "Trek"
    difficulty: Difficulty
    days: Annotated[int, Field(ge=1, le=60)]
    max_altitude_m: Annotated[int, Field(ge=0, le=8849)]
    price: Annotated[int, Field(ge=1, le=10_000_000)]   # whole rupees
    group_size: Annotated[int, Field(ge=1, le=100)]
    summary: Annotated[str, Field(min_length=10, max_length=2000)]
    photo: Annotated[Photo, AfterValidator(_photo_host)]
    seasons: Annotated[list[Season], Field(min_length=1, max_length=3)]


class DepartureCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: date
    seats_total: Seats


class SeatsUpdate(BaseModel):
    """The size of the batch. Seats already sold stay sold; `seats_left` is worked out from them."""
    model_config = ConfigDict(extra="forbid")
    seats_total: Seats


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


class LiveOut(BaseModel):
    """WebSocket visitors in this process, and its Redis subscription. Never changes the overall status."""
    connections: int
    redis: Literal["off", "ok", "down"]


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
    live: LiveOut
