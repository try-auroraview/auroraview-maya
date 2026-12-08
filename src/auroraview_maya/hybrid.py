"""Maya entry points over the shared Core Qt implementation."""

from __future__ import annotations

from typing import Any, Optional

from auroraview.integration.qt.bridge import QtObjectBridge
from auroraview.integration.qt.panel import HybridPanel
from auroraview.integration.qt.widgets import embed_in_widget

from ._execution import create_runtime
from .qt_utils import find_maya_widget

__all__ = ["MayaHybridPanel", "QtObjectBridge", "embed_in_widget", "embed_in_maya_control"]


def embed_in_maya_control(
    control_name: str,
    *,
    url: Optional[str] = None,
    html: Optional[str] = None,
    webview: Any = None,
    margins: int = 0,
    debug: bool = False,
    api: Any = None,
    **options: Any,
) -> Any:
    runtime = create_runtime()

    def mount() -> Any:
        target = find_maya_widget(control_name)
        if target is None:
            raise LookupError("Maya UI control {!r} was not found.".format(control_name))
        return embed_in_widget(
            target,
            url=url,
            html=html,
            webview=webview,
            margins=margins,
            debug=debug,
            api=api,
            **options,
        )

    return runtime.call(mount)


class MayaHybridPanel(HybridPanel):
    """Compatibility facade using Maya's host execution contract."""

    def __init__(self, **options: Any) -> None:
        runtime = options.pop("executor", None) or create_runtime()
        runtime.call(super().__init__, executor=runtime, **options)
