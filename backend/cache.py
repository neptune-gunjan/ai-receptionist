"""Async Cache — thin wrapper around redis.asyncio with graceful in-memory fallback."""
import json
import logging
import time
from typing import Any, Optional

import redis.asyncio as aioredis
from config import settings

logger = logging.getLogger(__name__)

_redis: Optional[aioredis.Redis] = None
_redis_disabled: bool = False
_memory_store: dict[str, tuple[Any, float]] = {}


def get_redis() -> Optional[aioredis.Redis]:
    global _redis, _redis_disabled

    if _redis_disabled:
        return None

    if _redis is None:
        try:
            _redis = aioredis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
            )
        except Exception as exc:
            logger.warning(
                "[Cache] Redis init failed. Using memory cache. %s",
                exc,
            )
            _redis_disabled = True
            return None

    return _redis


class _Cache:
    async def get(self, key: str) -> Any:
        r = get_redis()
        if r is not None:
            try:
                val = await r.get(key)
                if val is None:
                    return None
                try:
                    return json.loads(val)
                except (json.JSONDecodeError, TypeError):
                    return val
            except Exception as exc:
                global _redis_disabled
                logger.warning("[Cache] Redis offline (%s), switching to in-memory cache.", exc)
                _redis_disabled = True

        # In-Memory Fallback
        item = _memory_store.get(key)
        if not item:
            return None
        val, expiry = item
        if time.time() > expiry:
            _memory_store.pop(key, None)
            return None
        return val

    async def set(self, key: str, value: Any, timeout: int = 3600) -> None:
        r = get_redis()
        if r is not None:
            try:
                payload = json.dumps(value, default=str)
                await r.setex(key, timeout, payload)
                return
            except Exception as exc:
                global _redis_disabled
                logger.warning("[Cache] Redis offline (%s), switching to in-memory cache.", exc)
                _redis_disabled = True

        # In-Memory Fallback
        _memory_store[key] = (value, time.time() + timeout)

    async def add(self, key: str, value: Any, timeout: int = 3600) -> bool:
        """SET NX — returns True if key was created."""
        r = get_redis()
        if r is not None:
            try:
                payload = json.dumps(value, default=str)

                result = await r.set(
                    key,
                    payload,
                    nx=True,
                    ex=timeout,
                )   
                return result is not None
            except Exception as exc:
                global _redis_disabled
                logger.warning("[Cache] Redis offline (%s), switching to in-memory cache.", exc)
                _redis_disabled = True

        # In-Memory Fallback
        if key in _memory_store:
            _, expiry = _memory_store[key]
            if time.time() < expiry:
                return False
        _memory_store[key] = (value, time.time() + timeout)
        return True

    async def incr(self, key: str) -> int:
        r = get_redis()
        if r is not None:
            try:
                return await r.incr(key)
            except Exception as exc:
                global _redis_disabled
                logger.warning("[Cache] Redis offline (%s), switching to in-memory cache.", exc)
                _redis_disabled = True

        # In-Memory Fallback
        current_val, expiry = _memory_store.get(key, (0, time.time() + 3600))
        new_val = int(current_val) + 1
        _memory_store[key] = (new_val, expiry)
        return new_val

    async def delete(self, key: str) -> None:
        r = get_redis()
        if r is not None:
            try:
                await r.delete(key)
            except Exception:
                pass
        _memory_store.pop(key, None)

    async def close(self) -> None:
        """
        Close Redis connection gracefully.
        """

        r = get_redis()

        if r is None:
            return

        try:
            await r.aclose()
        except Exception:
            logger.exception("Failed to close Redis connection.")


cache = _Cache()
