import os
import tempfile
import time

# Configure the app for tests *before* any app module is imported.
_db_file = os.path.join(tempfile.mkdtemp(prefix="arthiksetu-test-"), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db_file}"
os.environ["AUTH_DEV_MODE"] = "1"
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_JWT_SECRET"] = "test-secret-at-least-32-bytes-long!!"

import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402,F401
from app.api import api_router  # noqa: E402
from app.db import Base, engine  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.include_router(api_router)
    return TestClient(app)


def dev_auth(subject: str = "worker-1") -> dict:
    return {"Authorization": f"Bearer dev:{subject}"}


def supabase_token(subject: str, **claims) -> str:
    payload = {
        "sub": subject,
        "aud": "authenticated",
        "exp": int(time.time()) + 3600,
        **claims,
    }
    return jwt.encode(payload, os.environ["SUPABASE_JWT_SECRET"], algorithm="HS256")
