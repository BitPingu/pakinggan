from functools import lru_cache

from upstash_redis import Redis

from app.core.config import settings


# Returns a cached Upstash Redis client.
@lru_cache(maxsize=1)
def get_redis_client() -> Redis:
    if not settings.UPSTASH_REDIS_REST_URL or not settings.UPSTASH_REDIS_REST_TOKEN:
        raise RuntimeError("Upstash Redis credentials are not configured.")

    return Redis(
        url=settings.UPSTASH_REDIS_REST_URL,
        token=settings.UPSTASH_REDIS_REST_TOKEN,
    )
