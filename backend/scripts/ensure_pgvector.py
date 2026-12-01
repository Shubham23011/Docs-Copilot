"""Ensure the pgvector extension is enabled before running Alembic migrations."""

import logging
from sqlalchemy import text

from app.db.session import engine


logger = logging.getLogger(__name__)


def ensure_pgvector_extension() -> None:
    """Create the pgvector extension if it is not already installed."""
    with engine.begin() as connection:
        already_installed = connection.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
        if already_installed:
            return

        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        logger.info("Enabled pgvector extension.")


if __name__ == "__main__":
    ensure_pgvector_extension()
