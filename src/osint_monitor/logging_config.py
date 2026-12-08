"""Backward-compatible logging shim.

Logging lives in :mod:`osint_monitor.utils.logging`; this module re-exports it so
older imports keep working without duplicating the implementation.
"""

from __future__ import annotations

from osint_monitor.utils.logging import configure_logging, get_logger

__all__ = ["configure_logging", "get_logger"]
