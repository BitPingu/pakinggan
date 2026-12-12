import hashlib
import ipaddress

from fastapi import HTTPException, Request

from app.core.redis import get_redis_client

# Atomically increments a request counter and sets its expiration.
RATE_LIMIT_SCRIPT = """
local count = redis.call("INCR", KEYS[1])

if count == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end

local ttl = redis.call("TTL", KEYS[1])

return {count, ttl}
"""


# Checks whether a request has exceeded its rate limit.
def check_rate_limit(
    identifier: str,
    scope: str,
    limit: int,
    window_seconds: int,
) -> tuple[bool, int]:
    if not identifier or not scope:
        raise ValueError("Rate-limit identifier and scope cannot be empty.")

    if limit <= 0 or window_seconds <= 0:
        raise ValueError("Rate limit and window must be positive.")

    # Hashes the identifier to avoid storing raw IP addresses or emails in Redis keys.
    identifier_hash = hashlib.sha256(identifier.encode()).hexdigest()
    redis_key = f"pakinggan:rate-limit:{scope}:{identifier_hash}"

    result = get_redis_client().eval(
        RATE_LIMIT_SCRIPT,
        keys=[redis_key],
        args=[window_seconds],
    )

    request_count = int(result[0])
    retry_after = int(result[1])

    return request_count > limit, retry_after


# Gets the visitor IP address from the trusted proxy header.
def get_client_ip(request: Request) -> str:
    client_ip = request.headers.get("CF-Connecting-IP")

    if client_ip:
        try:
            return str(ipaddress.ip_address(client_ip.strip()))
        except ValueError:
            pass

    return request.client.host if request.client else "unknown"


# Creates a FastAPI dependency that enforces a rate limit.
def rate_limit_dependency(
    scope: str,
    limit: int,
    window_seconds: int,
):
    def dependency(request: Request):
        identifier = get_client_ip(request)

        blocked, retry_after = check_rate_limit(
            identifier=identifier,
            scope=scope,
            limit=limit,
            window_seconds=window_seconds,
        )

        if blocked:
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(max(1, retry_after))},
            )

    return dependency
