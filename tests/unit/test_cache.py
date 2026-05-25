from stocks_api.cache import get_cache


async def test_get_cache_returns_singleton_in_memory_cache() -> None:
    cache_a = get_cache()
    cache_b = get_cache()
    assert cache_a is cache_b


async def test_cache_set_and_get_round_trip() -> None:
    cache = get_cache()
    await cache.set("test:k1", {"hello": "world"}, ttl=60)
    assert await cache.get("test:k1") == {"hello": "world"}
    await cache.delete("test:k1")


async def test_cache_returns_none_for_missing_key() -> None:
    cache = get_cache()
    assert await cache.get("test:missing-key-xyz") is None
