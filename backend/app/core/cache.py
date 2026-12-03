import threading
import time
from typing import Any, Callable, Optional, TypeVar

T = TypeVar("T")

_LOCK = threading.RLock()
_RESPONSE_CACHE: dict[str, tuple[float, Any]] = {}
_OWNER_CACHE: dict[int, tuple[float, Any]] = {}

DEFAULT_TTL_SECONDS = 30.0
OWNER_TTL_SECONDS = 60.0


def get_cached(key: str) -> Optional[Any]:
    now = time.monotonic()
    with _LOCK:
        entry = _RESPONSE_CACHE.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if now > expires_at:
            _RESPONSE_CACHE.pop(key, None)
            return None
        return value


def set_cached(key: str, value: Any, ttl: float = DEFAULT_TTL_SECONDS) -> Any:
    with _LOCK:
        _RESPONSE_CACHE[key] = (time.monotonic() + ttl, value)
    return value


def cached_call(key: str, fn: Callable[[], T], ttl: float = DEFAULT_TTL_SECONDS) -> T:
    hit = get_cached(key)
    if hit is not None:
        return hit
    val = fn()
    set_cached(key, val, ttl=ttl)
    return val


def invalidate_response_cache() -> None:
    with _LOCK:
        _RESPONSE_CACHE.clear()


def get_cached_owner(user_id: int) -> Optional[Any]:
    now = time.monotonic()
    with _LOCK:
        entry = _OWNER_CACHE.get(user_id)
        if not entry:
            return None
        expires_at, owner = entry
        if now > expires_at:
            _OWNER_CACHE.pop(user_id, None)
            return None
        return owner


def set_cached_owner(user_id: int, owner: Any) -> None:
    with _LOCK:
        _OWNER_CACHE[user_id] = (time.monotonic() + OWNER_TTL_SECONDS, owner)


def invalidate_owner_cache(user_id: Optional[int] = None) -> None:
    with _LOCK:
        if user_id is None:
            _OWNER_CACHE.clear()
        else:
            _OWNER_CACHE.pop(user_id, None)
