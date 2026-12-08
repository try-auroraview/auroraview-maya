"""Bind Core execution sessions to Maya's existing dispatcher."""

from __future__ import annotations

from typing import Any

from .dispatcher import MayaDispatcherBackend


def create_runtime() -> Any:
    from auroraview.runtime import HostRuntime

    return HostRuntime(MayaDispatcherBackend())
