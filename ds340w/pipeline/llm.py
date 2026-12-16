"""One LLM client for the whole project, with an on-disk cache.

Every request is keyed by a SHA-256 of its exact content (model, messages,
temperature, response format). A repeated request is answered from
results/cache/llm/ and costs nothing. Calls go through litellm, which also
reports the dollar cost of each response.

The key is read from the environment (OPENAI_API_KEY) by litellm and is never
printed or written to the cache.

Shared infrastructure: the judges and run_parent_judge.py call models through it.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from ds340w.report import RESULTS_DIR

CACHE_DIR = RESULTS_DIR / "cache" / "llm"
KEY_ENV = "OPENAI_API_KEY"


class NoAPIKey(RuntimeError):
    pass


def have_key() -> bool:
    return bool(os.environ.get(KEY_ENV))


def count_tokens(text: str) -> int:
    try:
        import tiktoken

        return len(tiktoken.get_encoding("o200k_base").encode(text))
    except Exception:
        return len(text) // 4


def price(model: str) -> tuple[float, float]:
    """(input, output) dollars per token from litellm's bundled price table."""
    import litellm

    c = litellm.model_cost.get(model) or litellm.model_cost.get(model.split("/")[-1]) or {}
    return c.get("input_cost_per_token", 0.0), c.get("output_cost_per_token", 0.0)


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = price(model)
    return input_tokens * pin + output_tokens * pout


def confirm_spend(calls: int, cost: float, yes: bool = False, note: str = "before any cache hits") -> bool:
    """Print the estimate, then decide whether paid calls may start.

    Without a key nothing is called. With a key, --yes or an interactive "y"
    is required, so a script never spends money without saying how much first.
    """
    print(f"  estimate: about {calls} API calls, about ${cost:.4f} ({note})")
    if not have_key():
        print(f"  {KEY_ENV} is not set: skipping, no API call made.")
        return False
    if yes:
        return True
    if not sys.stdin.isatty():
        print("  not confirmed: rerun with --yes to allow these calls.")
        return False
    return input("  Proceed? [y/N] ").strip().lower() == "y"


def retry_wait(message: str, attempt: int) -> float:
    # OpenAI says how long to wait ("try again in 1.019s"); otherwise back off, up to a minute
    m = re.search(r"try again in (\d+(?:\.\d+)?)(ms|s)", message)
    hint = (float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)) if m else 0.0
    return max(hint, min(60.0, 2.0 * 2**attempt)) + random.random() * 2


@dataclass
class LLMClient:
    cache_dir: Path = CACHE_DIR
    offline: bool = False  # True: only answer from the cache, never call the API
    calls: int = 0
    cache_hits: int = 0
    cost: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def request_key(self, request: dict) -> str:
        return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()

    def chat(
        self, model: str, messages: list[dict], temperature: float = 0.0, response_format: dict | None = None
    ) -> str:
        request = {"model": model, "messages": messages, "temperature": temperature, "response_format": response_format}
        path = self.cache_dir / f"{self.request_key(request)}.json"
        if path.exists():
            with self._lock:
                self.cache_hits += 1
            return json.loads(path.read_text())["content"]
        if self.offline:
            raise NoAPIKey("request not in the cache and offline mode is on")
        if not have_key():
            raise NoAPIKey(f"{KEY_ENV} is not set")

        import litellm

        kwargs = {"model": model, "messages": messages, "temperature": temperature}
        if response_format:
            kwargs["response_format"] = response_format
        res = self._complete(litellm, kwargs)
        content = res.choices[0].message.content
        cost = (res._hidden_params or {}).get("response_cost") or 0.0
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "request": request,
                    "content": content,
                    "cost": cost,
                    "usage": res.usage.model_dump() if res.usage else None,
                },
                indent=1,
            )
        )
        with self._lock:
            self.calls += 1
            self.cost += cost
        return content

    def _complete(self, litellm, kwargs: dict, tries: int = 15):
        # rate limits and server hiccups are retried with growing waits; a failed try costs nothing
        transient = (
            litellm.RateLimitError,
            litellm.APIConnectionError,
            litellm.Timeout,
            litellm.ServiceUnavailableError,
            litellm.InternalServerError,
        )
        for k in range(tries):
            try:
                return litellm.completion(**kwargs)
            except transient as exc:
                if k == tries - 1:
                    raise
                time.sleep(retry_wait(str(exc), k))

    def stats(self) -> str:
        return f"{self.calls} API calls, {self.cache_hits} answered from cache, ${self.cost:.4f} spent"
