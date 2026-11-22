import sys
from pathlib import Path

import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

API_DIR = Path(__file__).resolve().parents[2] / "platform-api"
WORKER_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(API_DIR))
sys.path.insert(0, str(WORKER_DIR))

from app.database import Base
import worker


@pytest.fixture
def db_session_factory(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine
    )

    Base.metadata.create_all(bind=engine)

    monkeypatch.setattr(
        worker,
        "SessionLocal",
        TestingSessionLocal
    )

    monkeypatch.setattr(worker, "MAX_ATTEMPTS", 3)
    monkeypatch.setattr(worker, "LEASE_DURATION_SECONDS", 60)
    monkeypatch.setattr(worker, "LEASE_RENEW_INTERVAL_SECONDS", 20)

    yield TestingSessionLocal

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
