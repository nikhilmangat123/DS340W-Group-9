"""The LLM client retries rate limits instead of stopping the run. No API calls.

Run with either:
    python -m pytest ds340w/tests
    python ds340w/tests/test_llm_retry.py
"""

from __future__ import annotations

import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ds340w.pipeline import llm  # noqa: E402


class RateLimitError(Exception):
    pass


class Other(Exception):
    pass


def fake_litellm(failures: int, error=RateLimitError):
    state = {"calls": 0}

    def completion(**kwargs):
        state["calls"] += 1
        if state["calls"] <= failures:
            raise error("429")
        return "ok"

    mod = types.SimpleNamespace(
        completion=completion,
        RateLimitError=RateLimitError,
        APIConnectionError=Other,
        Timeout=Other,
        ServiceUnavailableError=Other,
        InternalServerError=Other,
    )
    return mod, state


def test_rate_limit_is_retried():
    real_sleep = llm.time.sleep
    llm.time.sleep = lambda s: None
    try:
        client = llm.LLMClient(cache_dir=Path(tempfile.mkdtemp()))
        mod, state = fake_litellm(3)
        assert client._complete(mod, {}) == "ok" and state["calls"] == 4
        mod, state = fake_litellm(10)
        try:
            client._complete(mod, {}, tries=5)
            raise AssertionError("expected the rate limit to be raised after the last try")
        except RateLimitError:
            assert state["calls"] == 5
    finally:
        llm.time.sleep = real_sleep


def test_other_errors_are_not_retried():
    class Boom(Exception):
        pass

    client = llm.LLMClient(cache_dir=Path(tempfile.mkdtemp()))
    mod, state = fake_litellm(1, error=Boom)
    try:
        client._complete(mod, {})
        raise AssertionError("expected Boom")
    except Boom:
        assert state["calls"] == 1


def test_wait_follows_the_server_hint():
    msg = "Rate limit reached ... Please try again in 7.5s. Visit ..."
    assert 7.5 <= llm.retry_wait(msg, 0) <= 9.5
    assert 2.0 <= llm.retry_wait("try again in 300ms", 0) <= 4.0
    assert 60.0 <= llm.retry_wait("no hint", 10) <= 62.0


if __name__ == "__main__":
    import inspect

    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and inspect.isfunction(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
