from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from config import settings

# ------------------------------------------------------------------
# Database URL
# ------------------------------------------------------------------

DATABASE_URL = settings.async_db_url()

# ------------------------------------------------------------------
# SQLAlchemy Engine
# ------------------------------------------------------------------

if DATABASE_URL.startswith("sqlite"):

    engine = create_async_engine(
        DATABASE_URL,
        echo=settings.DEBUG,
        future=True,
        connect_args={
            "check_same_thread": False,
        },
    )

else:

    engine = create_async_engine(
        DATABASE_URL,
        echo=settings.DEBUG,
        future=True,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        pool_timeout=30,
        pool_recycle=1800,
    )

# ------------------------------------------------------------------
# Session Factory
# ------------------------------------------------------------------

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

# ------------------------------------------------------------------
# Base Model
# ------------------------------------------------------------------

class Base(DeclarativeBase):
    pass

# ------------------------------------------------------------------
# Dependency
# ------------------------------------------------------------------

async def get_db():
    """
    FastAPI dependency that provides an async database session.
    """

    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

# ------------------------------------------------------------------
# Shutdown Helper
# ------------------------------------------------------------------

async def close_db() -> None:
    """
    Close all database connections.
    """

    await engine.dispose()