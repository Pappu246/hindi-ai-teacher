#!/usr/bin/env python3
"""Validate the Hindi AI Teacher API keys against their live providers.

Checks each key with the lightest possible real API call so you can confirm
every key is live and correctly configured *before* running a full lesson.

Usage:
    python scripts/check_keys.py            # reads keys from environment / .env
    OPENAI_API_KEY=sk-... SARVAM_API_KEY=... python scripts/check_keys.py

Exit code 0 = all present keys are valid. Non-zero = at least one key failed.
Keys that are not set are reported as MISSING (not a failure) so you can run
this before setting everything.

Never prints the full key values — only a short prefix for identification.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

# Load a project-root .env if present (the app reads backend/../.env too).
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if _ENV_PATH.exists():
    for line in _ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("'\"")
        os.environ.setdefault(key, value)


def _prefix(value: str | None) -> str:
    if not value:
        return "<not set>"
    return value[:7] + "..." if len(value) > 10 else "***"


def check_openai(key: str | None) -> tuple[str, str]:
    if not key:
        return "MISSING", "OPENAI_API_KEY not set"
    try:
        # Lightest real call: list models (no tokens consumed).
        r = httpx.get(
            "https://api.openai.com/v1/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=15.0,
        )
        if r.status_code == 200:
            return "OK", "OpenAI key valid"
        if r.status_code == 401:
            return "FAIL", "OpenAI key rejected (401) — invalid or revoked"
        return "FAIL", f"OpenAI returned {r.status_code}: {r.text[:120]}"
    except httpx.HTTPError as exc:
        return "FAIL", f"OpenAI unreachable: {exc}"


def check_sarvam(key: str | None) -> tuple[str, str]:
    if not key:
        return "MISSING", "SARVAM_API_KEY not set"
    try:
        # Must match the app's actual SarvamTTSService call exactly:
        # endpoint https://api.sarvam.ai/text-to-speech (NO /v1) and the
        # api-subscription-key header. A wrong URL returns 404 (not auth
        # failure); a bad key returns 403.
        r = httpx.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={
                "api-subscription-key": key,
                "Content-Type": "application/json",
            },
            json={
                "text": "ष",
                "model": "bulbul:v4-flash",
                "language": "hi-IN",
            },
            timeout=20.0,
        )
        if r.status_code == 200:
            return "OK", "Sarvam key valid (audio synthesized)"
        if r.status_code == 403:
            return "FAIL", "Sarvam key rejected (403) — invalid or not verified"
        if r.status_code == 404:
            return "FAIL", "Sarvam endpoint 404 — check script URL mismatch"
        if r.status_code == 429:
            return "FAIL", "Sarvam quota exhausted (429) — check free-tier limit"
        return "FAIL", f"Sarvam returned {r.status_code}: {r.text[:120]}"
    except httpx.HTTPError as exc:
        return "FAIL", f"Sarvam unreachable: {exc}"


def check_tavily(key: str | None) -> tuple[str, str]:
    if not key:
        return "MISSING", "TAVILY_API_KEY not set"
    try:
        r = httpx.post(
            "https://api.tavily.com/search",
            json={
                "api_key": key,
                "query": "test",
                "max_results": 1,
                "search_depth": "basic",
            },
            timeout=15.0,
        )
        if r.status_code == 200:
            return "OK", "Tavily key valid (search returned)"
        if r.status_code == 401:
            return "FAIL", "Tavily key rejected (401) — invalid or revoked"
        if r.status_code == 429:
            return "FAIL", "Tavily quota exhausted (429) — check free-tier limit"
        return "FAIL", f"Tavily returned {r.status_code}: {r.text[:120]}"
    except httpx.HTTPError as exc:
        return "FAIL", f"Tavily unreachable: {exc}"


def check_serper(key: str | None) -> tuple[str, str]:
    if not key:
        return "MISSING", "SERPER_API_KEY not set"
    try:
        r = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": key, "Content-Type": "application/json"},
            json={"q": "test", "num": 1},
            timeout=15.0,
        )
        if r.status_code == 200:
            return "OK", "Serper key valid (search returned)"
        if r.status_code == 401 or r.status_code == 403:
            return "FAIL", f"Serper key rejected ({r.status_code}) — invalid or revoked"
        if r.status_code == 429:
            return "FAIL", "Serper quota exhausted (429) — check free-tier limit"
        return "FAIL", f"Serper returned {r.status_code}: {r.text[:120]}"
    except httpx.HTTPError as exc:
        return "FAIL", f"Serper unreachable: {exc}"


def main() -> int:
    # The app supports either research provider. Report whichever keys are set;
    # only fail if a *present* key is rejected.
    checks = [
        ("OPENAI_API_KEY", check_openai, os.environ.get("OPENAI_API_KEY")),
        ("SARVAM_API_KEY", check_sarvam, os.environ.get("SARVAM_API_KEY")),
        ("TAVILY_API_KEY", check_tavily, os.environ.get("TAVILY_API_KEY")),
        ("SERPER_API_KEY", check_serper, os.environ.get("SERPER_API_KEY")),
    ]
    print("Hindi AI Teacher — API key validation\n" + "-" * 46)
    results = []
    for name, checker, key in checks:
        status, detail = checker(key)
        results.append(status)
        print(f"[{status:7}] {name}  ({_prefix(key)})")
        print(f"          {detail}")
    print("-" * 46)
    if all(s == "MISSING" for s in results):
        print("No keys found. Set them in .env or as environment variables.")
        return 1
    # OpenAI + Sarvam are mandatory. Tavily OR Serper is the research provider
    # (the app supports either); at least one must be present-and-valid.
    core = {"OPENAI_API_KEY", "SARVAM_API_KEY"}
    core_status = {name: status for (name, _, _), status in zip(checks, results)}
    research_statuses = [s for (name, _, _), s in zip(checks, results)
                         if name in {"TAVILY_API_KEY", "SERPER_API_KEY"}]

    if any(core_status[name] == "FAIL" for name in core):
        print("RESULT: a mandatory key (OpenAI/Sarvam) is invalid. Fix it.")
        return 1
    # A research key is only a failure if present AND invalid.
    if any(s == "FAIL" for s in research_statuses):
        print("RESULT: a research key is present but invalid. Fix it or switch provider.")
        return 1
    if not any(s == "OK" for s in research_statuses):
        print("RESULT: no research provider key set. Get a Tavily OR Serper key.")
        return 1
    print("RESULT: all required keys are valid. You're ready to run a lesson.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
