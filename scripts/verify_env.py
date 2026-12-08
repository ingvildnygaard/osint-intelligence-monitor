"""End-to-end environment verification for the OSINT platform.

Checks Python, dependencies, configuration, source catalog, Ollama service,
model availability and a real structured-JSON inference. Exit code 0 means all
required checks passed.

Usage:
    .venv/bin/python scripts/verify_env.py
"""

from __future__ import annotations

import json
import platform
import sys
import tempfile
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from osint_monitor import __version__  # noqa: E402
from osint_monitor.config import Settings  # noqa: E402
from osint_monitor.logging_config import configure_logging, get_logger  # noqa: E402
from osint_monitor.sources import load_catalog  # noqa: E402

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))


def main() -> int:
    print(f"OSINT environment verification (platform={platform.platform()})")
    print(f"interpreter={sys.executable}")
    print(f"python={platform.python_version()}")
    print("-" * 70)

    check(
        "Python >= 3.11",
        sys.version_info >= (3, 11),
        platform.python_version(),
    )
    check("running inside project .venv", ".venv" in sys.executable, sys.executable)

    imports_ok = True
    for module in ("structlog", "pydantic", "pydantic_settings", "httpx", "feedparser", "yaml"):
        try:
            __import__(module)
        except ImportError as exc:  # pragma: no cover - only on broken env
            imports_ok = False
            check(f"import {module}", False, str(exc))
        else:
            check(f"import {module}", True)
    check("core dependencies importable", imports_ok)

    try:
        settings = Settings()
        check("settings load", True, settings.environment)
    except Exception as exc:  # pragma: no cover
        check("settings load", False, repr(exc))
        return 1

    try:
        catalog = load_catalog()
        check(
            "source catalog valid",
            True,
            f"{len(catalog.sources)} sources ({len(catalog.enabled_sources)} enabled)",
        )
    except Exception as exc:  # pragma: no cover
        check("source catalog valid", False, repr(exc))

    with tempfile.TemporaryDirectory() as tmp:
        log_file = Path(tmp) / "verify.jsonl"
        configure_logging(level="INFO", json_logs=True, log_file=log_file)
        log = get_logger(__name__)
        log.info("verification_started", version=__version__)
        lines = [line for line in log_file.read_text().splitlines() if line]
        parsed: dict[str, Any] = json.loads(lines[-1]) if lines else {}
        check(
            "structured JSON logging",
            parsed.get("event") == "verification_started" and "timestamp" in parsed,
            str(log_file),
        )

    base_url = settings.ollama_base_url.rstrip("/")
    try:
        response = httpx.get(f"{base_url}/api/version", timeout=10.0)
        response.raise_for_status()
        check("Ollama service reachable", True, response.json().get("version", "unknown"))
    except Exception as exc:  # pragma: no cover
        check("Ollama service reachable", False, repr(exc))
        print("\nOllama must be running: launchctl kickstart -k gui/$(id -u)/com.ollama.serve")
        return 1

    try:
        tags = httpx.get(f"{base_url}/api/tags", timeout=10.0).json()
        models = [m["name"] for m in tags.get("models", [])]
        check("model installed", settings.ollama_model in models, ", ".join(models))
    except Exception as exc:  # pragma: no cover
        check("model installed", False, repr(exc))
        return 1

    prompt = (
        "Return only a JSON object with keys "
        '"status" (string, value "ok"), "model" (string) and "score" (integer 1-10). '
        "No markdown, no explanation."
    )
    try:
        response = httpx.post(
            f"{base_url}/api/generate",
            json={
                "model": settings.ollama_model,
                "prompt": prompt,
                "format": "json",
                "stream": False,
                "options": {"temperature": 0, "num_predict": 80},
            },
            timeout=settings.ollama_timeout_seconds,
        )
        response.raise_for_status()
        text = response.json().get("response", "")
        payload = json.loads(text)
        ok = payload.get("status") == "ok" and isinstance(payload.get("score"), int)
        check("structured JSON inference", ok, text.strip()[:160])
    except Exception as exc:  # pragma: no cover
        check("structured JSON inference", False, repr(exc))

    print("-" * 70)
    failed = [name for name, ok, _ in results if not ok]
    if failed:
        print(f"FAILED ({len(failed)}): {', '.join(failed)}")
        return 1
    print(f"ALL CHECKS PASSED ({len(results)} checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
