"""
nova_pkg.bridge.telegram — Telegram bridge facade.

Responsibility: TelegramBridge class for remote chat channel.
"""
from __future__ import annotations

try:
    from nova_pkg.monolith import TelegramBridge  # type: ignore
except Exception:  # pragma: no cover
    TelegramBridge = None  # type: ignore

__all__ = ["TelegramBridge"]
