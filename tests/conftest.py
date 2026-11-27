"""Test settings: secrets are required (app/config.py), so tests set throwaway values."""

import os

os.environ.setdefault("SECRET_KEY", "test-only-not-a-real-secret")
os.environ.setdefault("TICK_SECRET", "test-only-not-a-real-secret")

# The app's own engine points at an empty in-memory database: a test that forgets the get_db
# override fails loudly ("no such table") instead of quietly using a Postgres from .env or CI
# (review of PR #3 by CS 2). Tests get their database from tests/api/conftest.py; the
# Postgres schema tests use TEST_DATABASE_URL.
os.environ["DATABASE_URL"] = "sqlite://"
