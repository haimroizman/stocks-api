"""Process-local in-memory cache for outbound HTTP calls.

The backend is `aiocache.SimpleMemoryCache` — swap for `RedisCache` in a
multi-instance deployment by changing this module only.
"""

from functools import lru_cache

from aiocache import BaseCache, SimpleMemoryCache  # type: ignore[import-untyped]


@lru_cache
def get_cache() -> BaseCache:
    return SimpleMemoryCache()
