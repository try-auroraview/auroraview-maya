# -*- coding: utf-8 -*-
"""Maya host metadata, using the shared AuroraView host contract."""

from __future__ import annotations

from typing import Any, Callable, Optional

try:
    from auroraview.adapter import EmbedMode, Feature, HostAdapter, ThreadModel, UiFramework
except ImportError:  # pragma: no cover - legacy Core kept these in submodules
    from auroraview.adapter.base import EmbedMode, HostAdapter, ThreadModel, UiFramework
    from auroraview.adapter.capability import Feature

from .dispatcher import MayaDispatcherBackend


class MayaHostAdapter(HostAdapter):
    """Autodesk Maya (Qt host). SDK imports remain lazy."""

    dispatcher_spec = "auroraview_maya.dispatcher:MayaDispatcherBackend"
    id = "maya"
    display_name = "Autodesk Maya"
    ui_framework = UiFramework.QT
    thread_model = ThreadModel.HOST_UI_THREAD
    embed_mode = EmbedMode.NATIVE_CHILD
    _dispatcher = None

    def _backend(self) -> MayaDispatcherBackend:
        """Return the adapter-owned dispatcher, created only on first use."""
        if self._dispatcher is None:
            self._dispatcher = MayaDispatcherBackend()
        return self._dispatcher

    def detect(self) -> bool:
        """Report whether Maya's dispatcher API is available."""
        try:
            return bool(self._backend().is_available())
        except Exception:
            return False

    def run_deferred(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Run *func* on Maya's owner thread without waiting for it."""
        self._backend().run_deferred(func, *args, **kwargs)

    def dispatcher_backend(self) -> str:
        """Return the stable name of the adapter-owned dispatcher."""
        return "MayaDispatcherBackend"

    def capabilities(self) -> int:
        """Declare the capabilities shared by Core's Qt host adapters."""
        return (
            Feature.NATIVE_EMBEDDING
            | Feature.MAIN_THREAD_DISPATCH
            | Feature.MULTI_WINDOW
            | Feature.OUT_OF_PROCESS
        )

    def version(self) -> Optional[str]:
        """Maya version, via ``maya.cmds.about``."""
        try:
            from maya import cmds

            return self._backend().run_sync(lambda: str(cmds.about(version=True)))
        except Exception:
            return None
