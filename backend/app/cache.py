"""
Async Redis Cache

Responsibilities
----------------
- Redis-backed temporary cache
- JSON serialization/deserialization
- Graceful in-memory fallback during Redis outages
- SET NX support for lightweight locks
- Atomic increment
- TTL support
- Explicit Redis health check
- Graceful shutdown

Important
---------
PostgreSQL remains the source of truth.

The in-memory fallback is process-local and should only be considered
a degraded-mode fallback. It must NOT be relied upon for distributed
locking or cross-instance coordination.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any

import redis.asyncio as redis
from redis.exceptions import RedisError

from config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_TTL = 3600
LOCK_TTL = 30

MEMORY_CACHE_MAX_SIZE = 10_000


# ---------------------------------------------------------------------------
# In-memory fallback
# ---------------------------------------------------------------------------


@dataclass
class _MemoryItem:
    value: Any
    expires_at: float


_memory_store: dict[str, _MemoryItem] = {}


def _cleanup_memory() -> None:
    """Remove expired entries from the in-memory fallback."""
    now = time.time()

    expired_keys = [
        key
        for key, item in _memory_store.items()
        if item.expires_at <= now
    ]

    for key in expired_keys:
        _memory_store.pop(key, None)


def _memory_get(key: str) -> Any | None:
    _cleanup_memory()

    item = _memory_store.get(key)

    if item is None:
        return None

    if item.expires_at <= time.time():
        _memory_store.pop(key, None)
        return None

    return item.value


def _memory_set(
    key: str,
    value: Any,
    timeout: int,
) -> None:
    _cleanup_memory()

    if len(_memory_store) >= MEMORY_CACHE_MAX_SIZE:
        # Remove oldest/first item.
        oldest_key = next(iter(_memory_store), None)

        if oldest_key is not None:
            _memory_store.pop(oldest_key, None)

    _memory_store[key] = _MemoryItem(
        value=value,
        expires_at=time.time() + timeout,
    )


def _memory_delete(key: str) -> None:
    _memory_store.pop(key, None)


# ---------------------------------------------------------------------------
# Redis client
# ---------------------------------------------------------------------------

_redis: redis.Redis | None = None


def get_redis() -> redis.Redis | None:
    """
    Lazily create the Redis client.

    This only creates the client object. Actual connectivity is verified
    when Redis commands are executed.
    """

    global _redis

    if _redis is not None:
        return _redis

    try:
        _redis = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            retry_on_timeout=True,
            health_check_interval=30,
        )

        return _redis

    except Exception:
        logger.exception("[Cache] Failed to initialize Redis client.")
        _redis = None
        return None


async def _disable_redis() -> None:
    """
    Close and reset the Redis client.

    We intentionally do NOT permanently disable Redis.

    If Redis comes back later, the next request will create a fresh
    connection.
    """

    global _redis

    if _redis is None:
        return

    try:
        await _redis.aclose()
    except Exception:
        logger.exception("[Cache] Failed to close Redis connection.")

    _redis = None


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def _serialize(value: Any) -> str:
    return json.dumps(
        value,
        default=str,
        ensure_ascii=False,
    )


def _deserialize(value: str) -> Any:
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return value


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------


class Cache:
    """
    Async Redis cache with graceful in-memory fallback.

    Redis:
        Used whenever available.

    Memory:
        Used only when Redis is unavailable.

    PostgreSQL:
        Remains the source of truth.
    """

    # ------------------------------------------------------------------
    # GET
    # ------------------------------------------------------------------

    async def get(self, key: str) -> Any | None:
        client = get_redis()

        if client is not None:
            try:
                value = await client.get(key)

                if value is None:
                    return None

                return _deserialize(value)

            except RedisError as exc:
                logger.warning(
                    "[Cache] Redis GET failed for key=%s: %s",
                    key,
                    exc,
                )

                await _disable_redis()

        return _memory_get(key)

    # ------------------------------------------------------------------
    # SET
    # ------------------------------------------------------------------

    async def set(
        self,
        key: str,
        value: Any,
        timeout: int = DEFAULT_TTL,
    ) -> bool:
        """
        Store a value with TTL.

        Returns:
            True when value was stored.
        """

        if timeout <= 0:
            raise ValueError("timeout must be greater than 0")

        client = get_redis()

        if client is not None:
            try:
                payload = _serialize(value)

                await client.setex(
                    key,
                    timeout,
                    payload,
                )

                return True

            except RedisError as exc:
                logger.warning(
                    "[Cache] Redis SET failed for key=%s: %s",
                    key,
                    exc,
                )

                await _disable_redis()

        _memory_set(
            key,
            value,
            timeout,
        )

        return True

    # ------------------------------------------------------------------
    # SET NX
    # ------------------------------------------------------------------

    async def add(
        self,
        key: str,
        value: Any,
        timeout: int = DEFAULT_TTL,
    ) -> bool:
        """
        Atomically create a key only if it doesn't already exist.

        Equivalent to:

            SET key value NX EX timeout

        Returns:
            True  -> key was created
            False -> key already exists
        """

        if timeout <= 0:
            raise ValueError("timeout must be greater than 0")

        client = get_redis()

        if client is not None:
            try:
                payload = _serialize(value)

                result = await client.set(
                    key,
                    payload,
                    nx=True,
                    ex=timeout,
                )

                return bool(result)

            except RedisError as exc:
                logger.warning(
                    "[Cache] Redis SET NX failed for key=%s: %s",
                    key,
                    exc,
                )

                await _disable_redis()

        # --------------------------------------------------------------
        # Memory fallback
        #
        # WARNING:
        # This is NOT distributed across multiple FastAPI workers.
        # --------------------------------------------------------------

        existing = _memory_get(key)

        if existing is not None:
            return False

        _memory_set(
            key,
            value,
            timeout,
        )

        return True

    # ------------------------------------------------------------------
    # INCR
    # ------------------------------------------------------------------

    async def incr(
        self,
        key: str,
        timeout: int = DEFAULT_TTL,
    ) -> int:
        """
        Atomically increment a numeric value.

        If the key doesn't exist, Redis starts it at 1.

        TTL behavior:
        - Existing key keeps its current TTL.
        - New key receives `timeout`.
        """

        if timeout <= 0:
            raise ValueError("timeout must be greater than 0")

        client = get_redis()

        if client is not None:
            try:
                value = await client.incr(key)

                # Apply TTL only to newly created key.
                if value == 1:
                    await client.expire(
                        key,
                        timeout,
                    )

                return int(value)

            except RedisError as exc:
                logger.warning(
                    "[Cache] Redis INCR failed for key=%s: %s",
                    key,
                    exc,
                )

                await _disable_redis()

        # Memory fallback
        _cleanup_memory()

        item = _memory_store.get(key)

        if item is None:
            new_value = 1
            expires_at = time.time() + timeout

        else:
            try:
                current_value = int(item.value)
            except (TypeError, ValueError):
                current_value = 0

            new_value = current_value + 1
            expires_at = item.expires_at

        _memory_store[key] = _MemoryItem(
            value=new_value,
            expires_at=expires_at,
        )

        return new_value

    # ------------------------------------------------------------------
    # DELETE
    # ------------------------------------------------------------------

    async def delete(self, key: str) -> bool:
        """
        Delete a cache entry.
        """

        deleted = False

        client = get_redis()

        if client is not None:
            try:
                result = await client.delete(key)
                deleted = bool(result)

            except RedisError as exc:
                logger.warning(
                    "[Cache] Redis DELETE failed for key=%s: %s",
                    key,
                    exc,
                )

                await _disable_redis()

        if key in _memory_store:
            _memory_delete(key)
            deleted = True

        return deleted

    # ------------------------------------------------------------------
    # EXISTS
    # ------------------------------------------------------------------

    async def exists(self, key: str) -> bool:
        client = get_redis()

        if client is not None:
            try:
                return bool(await client.exists(key))

            except RedisError as exc:
                logger.warning(
                    "[Cache] Redis EXISTS failed for key=%s: %s",
                    key,
                    exc,
                )

                await _disable_redis()

        return _memory_get(key) is not None

    # ------------------------------------------------------------------
    # TTL
    # ------------------------------------------------------------------

    async def ttl(self, key: str) -> int:
        """
        Return remaining TTL in seconds.

        Redis semantics:
            -1 = key exists but has no expiry
            -2 = key does not exist
        """

        client = get_redis()

        if client is not None:
            try:
                return int(await client.ttl(key))

            except RedisError as exc:
                logger.warning(
                    "[Cache] Redis TTL failed for key=%s: %s",
                    key,
                    exc,
                )

                await _disable_redis()

        item = _memory_store.get(key)

        if item is None:
            return -2

        remaining = int(item.expires_at - time.time())

        if remaining <= 0:
            _memory_delete(key)
            return -2

        return remaining

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    async def health_check(self) -> bool:
        """
        Check whether Redis is currently reachable.
        """

        client = get_redis()

        if client is None:
            return False

        try:
            await client.ping()
            return True

        except RedisError as exc:
            logger.warning(
                "[Cache] Redis health check failed: %s",
                exc,
            )

            await _disable_redis()
            return False

    # ------------------------------------------------------------------
    # CLEAR MEMORY
    # ------------------------------------------------------------------

    async def clear_memory(self) -> None:
        """
        Clear the process-local fallback cache.

        Useful for testing.
        """

        _memory_store.clear()

    # ------------------------------------------------------------------
    # CLOSE
    # ------------------------------------------------------------------

    async def close(self) -> None:
        """
        Gracefully close Redis.
        """

        await _disable_redis()

        _memory_store.clear()


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

cache = Cache()


# ---------------------------------------------------------------------------
# Backward-compatible helper
# ---------------------------------------------------------------------------

async def close_redis() -> None:
    """
    Compatibility helper for application shutdown.

    Example:

        @app.on_event("shutdown")
        async def shutdown():
            await close_redis()
    """

    await cache.close()