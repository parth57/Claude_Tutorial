import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import database.db as db  # noqa: E402

# Point the data layer at a throwaway file BEFORE importing app, because
# importing app runs init_db()/seed_db(). get_db() reads DB_PATH at call time.
_TMP_DIR = tempfile.mkdtemp(prefix="spendly-tests-")
db.DB_PATH = os.path.join(_TMP_DIR, "test.db")

from app import app as flask_app  # noqa: E402


@pytest.fixture
def app():
    """Fresh, seeded database for every test (required by pytest-flask)."""
    if os.path.exists(db.DB_PATH):
        os.remove(db.DB_PATH)
    db.init_db()
    db.seed_db()
    flask_app.config.update(TESTING=True)
    yield flask_app


@pytest.fixture
def demo_user_id(app):
    return db.get_user_by_email("demo@spendly.com")["id"]


@pytest.fixture
def empty_user_id(app):
    return db.create_user("Empty User", "empty@example.com", "password123")


@pytest.fixture
def auth_client(client):
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})
    return client
