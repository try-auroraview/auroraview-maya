# -*- coding: utf-8 -*-
"""Native Autodesk Maya ``workspaceControl`` docking for AuroraView widgets.

Wraps Maya's native ``cmds.workspaceControl`` so any ``QtWebView``,
``MayaHybridPanel``, or custom Qt ``QWidget`` can dock natively into Maya's
main window regions, tab alongside built-in panels (Outliner, Attribute Editor,
Channel Box), float cleanly, and tear down without leaving zombie HWNDs.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

from auroraview.integration.qt.lifetime import observe_widget_lifetime
from auroraview.runtime import on_host_thread as on_owner

from ._execution import create_runtime
from ._session import PanelSession
from .qt_utils import find_maya_widget

logger = logging.getLogger(__name__)

__all__ = [
    "DOCK_AREAS",
    "MayaWorkspaceDock",
    "close_all_docks",
    "close_dock",
    "dock_webview",
    "get_dock",
    "list_docks",
]

DOCK_AREAS: Tuple[str, ...] = ("left", "right", "top", "bottom", "floating")

_ACTIVE_DOCKS: Dict[str, "MayaWorkspaceDock"] = {}


def get_dock(control_name: str) -> Optional["MayaWorkspaceDock"]:
    """Return an active ``MayaWorkspaceDock`` by control name, if registered."""
    return _ACTIVE_DOCKS.get(control_name)


def list_docks() -> List[str]:
    """Return sorted names of currently tracked ``MayaWorkspaceDock`` instances."""
    return sorted(_ACTIVE_DOCKS.keys())


def close_dock(control_name: str) -> bool:
    """Close and unregister a tracked dock by name."""
    dock = _ACTIVE_DOCKS.get(control_name)
    if dock is None:
        return False
    dock.close()
    return True


def close_all_docks() -> int:
    """Close every tracked ``MayaWorkspaceDock`` cleanly."""
    count = 0
    for name in list(_ACTIVE_DOCKS.keys()):
        if close_dock(name):
            count += 1
    return count


class MayaWorkspaceDock:
    """Native Maya ``workspaceControl`` host for any Qt or AuroraView widget."""

    def __init__(
        self,
        control_name: str,
        title: str,
        widget: Any = None,
        *,
        widget_factory: Optional[Callable[[Any], Any]] = None,
        area: str = "right",
        tab_to_control: Optional[Tuple[str, int]] = None,
        initial_width: int = 420,
        initial_height: int = 640,
        retain: bool = False,
        on_close: Optional[Callable[[], Any]] = None,
        executor: Any = None,
        owns_widget: bool = True,
    ) -> None:
        if area not in DOCK_AREAS:
            raise ValueError(
                "Invalid Maya dock area {!r}; expected one of {}".format(area, DOCK_AREAS)
            )
        if widget is None and widget_factory is None:
            raise ValueError("Provide either widget or widget_factory for MayaWorkspaceDock.")
        self._executor = executor if executor is not None else create_runtime()
        self._owns_widget = owns_widget
        self._session: Optional[PanelSession] = None
        self.control_name = control_name
        self.title = title
        self.widget = widget
        self._widget_factory = widget_factory
        self.area = area
        self.tab_to_control = tab_to_control
        self.initial_width = int(initial_width)
        self.initial_height = int(initial_height)
        self.retain = bool(retain)
        self._on_close = on_close
        self._closed = False
        self._container_widget: Any = None

    @on_owner
    def is_open(self) -> bool:
        """Return True if the Maya ``workspaceControl`` currently exists."""
        if self._closed:
            return False
        try:
            from maya import cmds

            return bool(cmds.workspaceControl(self.control_name, query=True, exists=True))
        except Exception:
            return False

    @on_owner
    def show(self, *, replace: bool = True) -> "MayaWorkspaceDock":
        """Create (or replace) the Maya ``workspaceControl`` and mount ``self.widget``."""
        from maya import cmds

        if _ACTIVE_DOCKS.get(self.control_name) is self and self.is_open():
            self.raise_()
            return self
        if self._session is not None and not self._closed and not self.is_open():
            self._release_widget(self._session)
        if self._closed:
            if self._widget_factory is None:
                raise RuntimeError("A closed dock needs a widget_factory to reopen.")
            self.widget = None
            self._container_widget = None

        if replace:
            existing = _ACTIVE_DOCKS.get(self.control_name)
            if existing is not None and existing is not self:
                existing.close()
            if cmds.workspaceControl(self.control_name, query=True, exists=True):
                cmds.deleteUI(self.control_name, control=True)

        session = PanelSession()
        self._session = session
        kwargs: Dict[str, Any] = {
            "label": self.title,
            "retain": self.retain,
            "floating": self.area == "floating",
            "initialWidth": self.initial_width,
            "initialHeight": self.initial_height,
            "widthProperty": "preferred",
            "heightProperty": "preferred",
            "closeCommand": lambda *_args: self._release_widget(session),
        }
        if self.tab_to_control is not None:
            kwargs["tabToControl"] = list(self.tab_to_control)
        elif self.area != "floating":
            kwargs["dockToMainWindow"] = [self.area, False]

        self._closed = False
        try:
            cmds.workspaceControl(self.control_name, **kwargs)
            self._mount_widget_into_control()
        except Exception:
            self.close()
            raise
        _ACTIVE_DOCKS[self.control_name] = self
        return self

    def _mount_widget_into_control(self) -> None:
        """Attach ``self.widget`` to the Qt container owned by ``workspaceControl``."""
        container = find_maya_widget(self.control_name)
        if container is None:
            raise RuntimeError(
                "Could not locate Qt widget for Maya workspaceControl {!r}".format(
                    self.control_name
                )
            )
        self._container_widget = container

        if hasattr(container, "winId"):
            try:
                container.winId()
            except Exception:
                pass

        if self.widget is None and self._widget_factory is not None:
            self.widget = self._widget_factory(container)

        if self._session is not None:
            if self._owns_widget:
                self._session.own_widget(self.widget)
            elif callable(getattr(self.widget, "setParent", None)):
                parent_fn = getattr(self.widget, "parent", None)
                previous_parent = parent_fn() if callable(parent_fn) else None
                widget = self.widget
                self._session.add(lambda: widget.setParent(previous_parent))
            if self._on_close is not None:
                self._session.add(self._on_close)
            session = self._session
            self._session.add(
                observe_widget_lifetime(container, lambda: self._release_widget(session))
            )

        layout = container.layout()
        if layout is None:
            from qtpy.QtWidgets import QVBoxLayout

            layout = QVBoxLayout(container)
        try:
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
        except Exception:
            pass

        parent_fn = getattr(self.widget, "parent", None)
        current_parent = parent_fn() if callable(parent_fn) else None
        if current_parent is not container and hasattr(self.widget, "setParent"):
            self.widget.setParent(container)
        layout.addWidget(self.widget)
        if hasattr(self.widget, "show"):
            self.widget.show()

    @on_owner
    def redock(
        self,
        *,
        area: Optional[str] = None,
        tab_to_control: Optional[Tuple[str, int]] = None,
    ) -> None:
        """Move an open dock to a new Maya region, tab target, or floating state."""
        from maya import cmds

        if not self.is_open():
            raise RuntimeError(
                "Cannot redock closed Maya workspaceControl {!r}".format(self.control_name)
            )
        if area is not None:
            if area not in DOCK_AREAS:
                raise ValueError(
                    "Invalid Maya dock area {!r}; expected one of {}".format(area, DOCK_AREAS)
                )
            self.area = area
        if tab_to_control is not None:
            self.tab_to_control = tab_to_control
            cmds.workspaceControl(
                self.control_name,
                edit=True,
                floating=False,
                tabToControl=list(tab_to_control),
            )
        elif self.area == "floating":
            cmds.workspaceControl(self.control_name, edit=True, floating=True)
        else:
            cmds.workspaceControl(
                self.control_name,
                edit=True,
                floating=False,
                dockToMainWindow=[self.area, False],
            )

    @on_owner
    def raise_(self) -> None:
        """Bring the docked control to the foreground inside Maya."""
        if not self.is_open():
            return
        from maya import cmds

        cmds.workspaceControl(self.control_name, edit=True, restore=True)

    @on_owner
    def add_cleanup(self, callback: Callable[[], Any]) -> None:
        """Attach a bridge or subscription to the current panel's lifetime."""
        if self._session is None:
            raise RuntimeError("Panel is not open")
        self._session.add(callback)

    @on_owner
    def _release_widget(self, session: Optional[PanelSession] = None) -> None:
        """Release exactly the session that received a native close callback."""
        if session is not None and session is not self._session:
            return
        if self._closed:
            return
        self._closed = True
        if _ACTIVE_DOCKS.get(self.control_name) is self:
            _ACTIVE_DOCKS.pop(self.control_name, None)
        if self._session is not None:
            self._session.close()

    @on_owner
    def close(self) -> None:
        """Dispose the hosted widget and delete the Maya ``workspaceControl``."""
        if self._closed:
            return
        current = _ACTIVE_DOCKS.get(self.control_name)
        if current is not None and current is not self:
            return
        try:
            self._release_widget()
        finally:
            from maya import cmds

            if cmds.workspaceControl(self.control_name, query=True, exists=True):
                cmds.deleteUI(self.control_name, control=True)


# Preserve the historical import path without coupling dock ownership to the facade.
from ._compat import dock_webview  # noqa: E402
