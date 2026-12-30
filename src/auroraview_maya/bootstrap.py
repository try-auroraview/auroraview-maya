"""Explicit activation in Core registries; no import-time registration."""

from __future__ import annotations


def register() -> None:
    """Register Maya through Core's public host-adapter contract.

    Core 0.5.11 and newer expose ``register_host_adapter``. Older Core builds
    retain the host registry method, so keep that path as a compatibility
    fallback without importing Core's private dispatcher registry.
    """
    from .host import MayaHostAdapter

    try:
        from auroraview.adapter import AdapterPriority
    except ImportError:  # pragma: no cover - pre-priority Core compatibility
        priority = 200
    else:
        priority = AdapterPriority.MAYA
    try:
        from auroraview.adapter import register_host_adapter
    except ImportError:  # pragma: no cover - pre-public Core compatibility
        from auroraview.adapter import get_host_registry

        get_host_registry().register(MayaHostAdapter, priority=priority, name="maya")
    else:
        register_host_adapter(MayaHostAdapter, priority=priority, name="maya")
