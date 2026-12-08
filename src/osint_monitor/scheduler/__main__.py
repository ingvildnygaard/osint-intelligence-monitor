"""Allow ``python -m osint_monitor.scheduler`` to run one cycle or loop."""

from __future__ import annotations

from osint_monitor.scheduler.daily_scheduler import main

if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
