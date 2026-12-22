"""Activate both Maya slots through Core without detecting any SDK."""

from __future__ import annotations


def register() -> None:
    """Activate Maya on the owner thread before creating views."""
    from auroraview.adapter import register_host_package

    from .dispatcher import MayaDispatcherBackend
    from .host import MayaHostAdapter

    register_host_package(MayaHostAdapter, MayaDispatcherBackend)
