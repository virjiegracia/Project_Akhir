"""Dekorator cache yang memakai ``st.cache_data`` saat berjalan di dalam Streamlit,
dan cache TTL in-memory sederhana saat berjalan di luar Streamlit (pytest, check_api.py).

Seperti ``st.cache_data``, argumen yang namanya diawali garis bawah (``_api_key``,
``_stats``) TIDAK ikut dijadikan kunci cache.
"""
from __future__ import annotations

import functools
import inspect
import threading
import time
from typing import Any, Callable


def _streamlit_runtime_exists() -> bool:
    try:
        from streamlit import runtime

        return runtime.exists()
    except Exception:
        return False


def cache_data(ttl: int = 3600) -> Callable:
    def decorator(func: Callable) -> Callable:
        signature = inspect.signature(func)
        local_cache: dict[tuple, tuple[float, Any]] = {}
        lock = threading.Lock()
        st_cached: dict[str, Callable] = {}

        def local_call(*args: Any, **kwargs: Any) -> Any:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            key = tuple((name, repr(value)) for name, value in bound.arguments.items()
                        if not name.startswith("_"))
            now = time.time()
            with lock:
                hit = local_cache.get(key)
                if hit and now - hit[0] < ttl:
                    return hit[1]
            value = func(*args, **kwargs)
            with lock:
                local_cache[key] = (now, value)
            return value

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if _streamlit_runtime_exists():
                if "fn" not in st_cached:
                    import streamlit as st

                    st_cached["fn"] = st.cache_data(ttl=ttl, show_spinner=False)(func)
                return st_cached["fn"](*args, **kwargs)
            return local_call(*args, **kwargs)

        def clear() -> None:
            with lock:
                local_cache.clear()
            if "fn" in st_cached:
                try:
                    st_cached["fn"].clear()
                except Exception:
                    pass

        wrapper.clear = clear  # type: ignore[attr-defined]
        return wrapper

    return decorator
