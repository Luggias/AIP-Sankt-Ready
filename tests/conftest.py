"""Test settings: secrets are required (app/config.py), so tests set throwaway values."""

import os

os.environ.setdefault("SECRET_KEY", "test-only-not-a-real-secret")
os.environ.setdefault("TICK_SECRET", "test-only-not-a-real-secret")
