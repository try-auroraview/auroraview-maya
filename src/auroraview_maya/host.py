# -*- coding: utf-8 -*-
"""Maya host metadata, using the shared AuroraView host contract."""

from __future__ import annotations

from typing import Optional

from auroraview.adapter.base import EmbedMode, ThreadModel, UiFramework
from auroraview.adapter.hosts import DispatcherBackedHostAdapter

try:
    from auroraview.adapter.hosts import QtHostAdapterMixin
except ImportError:  # pragma: no cover - newer Core removed QtHostAdapterMixin

    class QtHostAdapterMixin(object):  # type: ignore[no-redef]
        ui_framework = UiFramework.QT
        thread_model = ThreadModel.HOST_UI_THREAD
        embed_mode = EmbedMode.NATIVE_CHILD


class MayaHostAdapter(QtHostAdapterMixin, DispatcherBackedHostAdapter):
    """Autodesk Maya (Qt host). SDK imports remain lazy."""

    dispatcher_spec = "auroraview_maya.dispatcher:MayaDispatcherBackend"
    id = "maya"
    display_name = "Autodesk Maya"

    def version(self) -> Optional[str]:
        """Maya version, via ``maya.cmds.about``."""
        try:
            from maya import cmds

            return self._backend().run_sync(lambda: str(cmds.about(version=True)))
        except Exception:
            return None
