from __future__ import annotations

import logging
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings
from app.models import Base

logger = logging.getLogger(__name__)


# ==========================================================
# Database URL
# ==========================================================

DATABASE_URL = settings.async_db_url()


# ==========================================================
# Engine Configuration
# ==========================================================

def create_engine() -> AsyncEngine:
    """
    Create the async SQLAlchemy engine.

    SQLite:
        Uses SQLite-compatible configuration.

    PostgreSQL:
        Uses connection pooling and connection health checks.
    """

    # ------------------------------------------------------
    # SQLite
    # ------------------------------------------------------

    if DATABASE_URL.startswith("sqlite"):

        logger.info("[DB] Using SQLite database")

        return create_async_engine(
            DATABASE_URL,
            echo=settings.DEBUG,
            connect_args={
                "check_same_thread": False,
            },
        )

    # ------------------------------------------------------
    # PostgreSQL
    # ------------------------------------------------------

    logger.info("[DB] Using PostgreSQL database")

    return create_async_engine(
        DATABASE_URL,
        echo=settings.DEBUG,

        # Connection health
        pool_pre_ping=True,

        # Connection pool
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_recycle=settings.DB_POOL_RECYCLE,
    )


engine: AsyncEngine = create_engine()


# ==========================================================
# Session Factory
# ==========================================================

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


# ==========================================================
# FastAPI Dependency
# ==========================================================

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that provides an AsyncSession.
    """

    async with AsyncSessionLocal() as session:

        try:
            yield session

        except Exception:
            await session.rollback()
            raise


# ==========================================================
# Database Health Check
# ==========================================================

async def check_db_health() -> bool:
    """
    Check whether the database is reachable.
    """

    try:

        async with engine.connect() as connection:

            await connection.exec_driver_sql(
                "SELECT 1"
            )

        return True

    except Exception:

        logger.exception(
            "[DB] Database health check failed"
        )

        return False


# ==========================================================
# Shutdown
# ==========================================================

async def close_db() -> None:
    """
    Dispose SQLAlchemy engine and close
    all database connections.
    """

    logger.info(
        "[DB] Closing database connections"
    )

    await engine.dispose()

    logger.info(
        "[DB] Database connections closed"
    )