"""One panel owns its callbacks and borrowed/owned widget contract."""

from __future__ import annotations

from typing import Any, Callable

from auroraview.runtime import ResourceScope


class PanelSession:
    def __init__(self) -> None:
        self.resources = ResourceScope()

    @property
    def closed(self) -> bool:
        return self.resources.closed

    def add(self, cleanup: Callable[[], Any]) -> None:
        self.resources.add(cleanup)

    def own_widget(self, widget: Any) -> None:
        # Preserve the public custom-widget contract; register each operation
        # explicitly so one failed cleanup cannot skip the remaining operation.
        self.resources.add(widget.close)
        dispose = getattr(widget, "dispose", None)
        if callable(dispose):
            self.resources.add(dispose)

    def close(self) -> None:
        self.resources.close()
