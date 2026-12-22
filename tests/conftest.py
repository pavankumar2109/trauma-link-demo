"""Pytest session setup for TRAUMA-LINK backend tests."""

import os

# Set a dedicated test-only secret before any test module imports config/main.
os.environ.setdefault("TRAUMA_LINK_SECRET_KEY", "test-only-secret-key-for-pytest-suite-do-not-use-in-prod")
