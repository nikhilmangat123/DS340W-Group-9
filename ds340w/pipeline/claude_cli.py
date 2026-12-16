"""Calls to Claude through the `claude -p` command line, cached on disk.

Used for the rewriter and the claims checker. The CLI runs on the user's
Claude subscription: ANTHROPIC_API_KEY is removed from its environment so it
cannot fall back to API billing, and it runs in an empty folder with no tools
and no MCP servers so nothing but our prompt reaches the model. The CLI has no
temperature setting. A usage-limit error is not a failure: we wait for the
reset time and try again.

Shared infrastructure: the blind ratings in manipulation.py (Study 2) use it too.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from ds340w.report import RESULTS_DIR

CACHE_DIR = RESULTS_DIR / "cache" / "claude"
DEFAULT_MODEL = "claude-sonnet-5-5"
FALLBACK_RESET = (5, 41)  # local time to wait for when the error gives none
ON_WAIT = None  # optional function(reset datetime, message) used when an instance has no on_wait
LIMIT_WORDS = re.compile(r"usage limit|limit reached|rate limit|resets? at|out of (extra )?usage", re.I)


class ClaudeError(RuntimeError):
    pass


class UsageLimit(ClaudeError):
    def __init__(self, message: str, reset: dt.datetime):
        super().__init__(message)
        self.reset = reset


def reset_time(text: str, now: dt.datetime | None = None) -> dt.datetime:
    """When to try again, from an error like "resets 5:40am"; falls back to 5:41."""
    now = now or dt.datetime.now()
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*([ap]m)", text, re.I)
    if m:
        hour = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        t = now.replace(hour=hour, minute=int(m.group(2) or 0), second=0, microsecond=0) + dt.timedelta(minutes=1)
    else:
        t = now.replace(hour=FALLBACK_RESET[0], minute=FALLBACK_RESET[1], second=0, microsecond=0)
    if t <= now:
        t += dt.timedelta(days=1)
    return t


@dataclass
class ClaudeCLI:
    model: str = DEFAULT_MODEL
    cache_dir: Path = CACHE_DIR
    timeout: int = 900
    on_wait: object = None  # called with (reset datetime, message) before sleeping
    calls: int = 0
    cache_hits: int = 0
    notional_cost: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _wait_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def key(self, system: str, prompt: str, schema: dict) -> str:
        blob = json.dumps({"model": self.model, "system": system, "prompt": prompt, "schema": schema}, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def run(self, system: str, prompt: str, schema: dict) -> dict:
        """The structured output of one call (cached by the exact request)."""
        path = self.cache_dir / f"{self.key(system, prompt, schema)}.json"
        if path.exists():
            with self._lock:
                self.cache_hits += 1
            return json.loads(path.read_text())["output"]
        while True:
            try:
                out, cost = self._call(system, prompt, schema)
                break
            except UsageLimit as exc:
                self._wait(exc)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "model": self.model,
                    "system": system,
                    "prompt": prompt,
                    "schema": schema,
                    "output": out,
                    "notional_cost": cost,
                },
                indent=1,
            )
        )
        with self._lock:
            self.calls += 1
            self.notional_cost += cost
        return out

    def _wait(self, exc: UsageLimit) -> None:
        # one thread sleeps; the others queue behind it and then retry
        with self._wait_lock:
            if dt.datetime.now() < exc.reset:
                hook = self.on_wait or ON_WAIT
                if hook:
                    hook(exc.reset, str(exc))
                time.sleep(max(0.0, (exc.reset - dt.datetime.now()).total_seconds()))

    def _call(self, system: str, prompt: str, schema: dict) -> tuple[dict, float]:
        workdir = self.cache_dir / "_cwd"
        workdir.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        cmd = [
            "claude",
            "-p",
            "--model",
            self.model,
            "--system-prompt",
            system,
            "--tools",
            "",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema),
        ]
        try:
            proc = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True, cwd=workdir, env=env, timeout=self.timeout
            )
        except subprocess.TimeoutExpired:
            raise ClaudeError(f"claude -p timed out after {self.timeout}s")
        text = proc.stdout + "\n" + proc.stderr
        try:
            res = json.loads(proc.stdout)
        except json.JSONDecodeError:
            res = None
        if res is None or proc.returncode != 0 or res.get("is_error"):
            detail = (res or {}).get("result") or text
            if LIMIT_WORDS.search(str(detail)):
                raise UsageLimit(str(detail)[:300], reset_time(str(detail)))
            raise ClaudeError(f"claude -p failed (exit {proc.returncode}): {str(detail)[:300]}")
        used = list((res.get("modelUsage") or {}).keys())
        if used and self.model not in used:
            raise ClaudeError(f"asked for {self.model}, CLI reports {used}")
        out = res.get("structured_output")
        if out is None:
            try:
                out = json.loads(res.get("result") or "")
            except json.JSONDecodeError:
                raise ClaudeError("no structured output in the reply")
        return out, float(res.get("total_cost_usd") or 0.0)

    def stats(self) -> str:
        return (
            f"{self.calls} claude -p calls, {self.cache_hits} from cache, "
            f"${self.notional_cost:.2f} notional (subscription)"
        )
