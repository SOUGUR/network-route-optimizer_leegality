"""Settings used by pytest and mypy. DATABASE_URL must still point to a PostgreSQL server;
pytest-django creates and destroys a separate ``test_<dbname>`` database automatically."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key-not-for-production")

from config.settings import *  # noqa: F403
