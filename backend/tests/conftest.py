"""Tests run against a real Postgres (row locks and SKIP LOCKED can't be faked with SQLite).

    docker compose up -d db redis
    DATABASE_URL=postgresql+psycopg://mounttrave:mounttrave@localhost:5432/mounttrave_test pytest
"""
import os

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://mounttrave:mounttrave@localhost:5432/mounttrave_test")
os.environ["QUEUE_BACKEND"] = "postgres"
os.environ.pop("QUEUE_URL", None)
os.environ["CONFIRM_DELAY_S"] = "0"
os.environ.setdefault("REDIS_URL", "")   # tests/test_cache.py brings its own; set it to run everything cached
os.environ["WORKER_EMBEDDED"] = "false"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.config import get_settings  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="session", autouse=True)
def database():
    url = make_url(get_settings().database_url)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        c.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()
    command.upgrade(Config(os.path.join(HERE, "alembic.ini")), "head")
    yield


@pytest.fixture(autouse=True)
def fresh_data(database):
    from app.seed import seed
    seed(reset=True)


@pytest.fixture
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def booking_body():
    return {"journey_slug": "markha-valley", "departure_id": "markha-valley-2027-06-12", "guests": 2,
            "lead_name": "Asha Rao", "email": "asha@example.com", "phone": "+91 98765 43210"}
