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
    ) -> None:
        if area not in DOCK_AREAS:
            raise ValueError(
                "Invalid Maya dock area {!r}; expected one of {}".format(area, DOCK_AREAS)
            )
        if widget is None and widget_factory is None:
            raise ValueError("Provide either widget or widget_factory for MayaWorkspaceDock.")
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

    def is_open(self) -> bool:
        """Return True if the Maya ``workspaceControl`` currently exists."""
        if self._closed:
            return False
        try:
            from maya import cmds

            return bool(cmds.workspaceControl(self.control_name, query=True, exists=True))
        except Exception:
            return False

    def show(self, *, replace: bool = True) -> "MayaWorkspaceDock":
        """Create (or replace) the Maya ``workspaceControl`` and mount ``self.widget``."""
        from maya import cmds

        if _ACTIVE_DOCKS.get(self.control_name) is self and self.is_open():
            self.raise_()
            return self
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

        kwargs: Dict[str, Any] = {
            "label": self.title,
            "retain": self.retain,
            "floating": self.area == "floating",
            "initialWidth": self.initial_width,
            "initialHeight": self.initial_height,
            "widthProperty": "preferred",
            "heightProperty": "preferred",
            "closeCommand": self._release_widget,
        }
        if self.tab_to_control is not None:
            kwargs["tabToControl"] = list(self.tab_to_control)
        elif self.area != "floating":
            kwargs["dockToMainWindow"] = [self.area, False]

        cmds.workspaceControl(self.control_name, **kwargs)
        self._closed = False
        try:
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

    def raise_(self) -> None:
        """Bring the docked control to the foreground inside Maya."""
        if not self.is_open():
            return
        from maya import cmds

        cmds.workspaceControl(self.control_name, edit=True, restore=True)

    def _release_widget(self, *_args: Any) -> None:
        """Release Python and WebView resources for either native or explicit close."""
        if self._closed:
            return
        self._closed = True
        if _ACTIVE_DOCKS.get(self.control_name) is self:
            _ACTIVE_DOCKS.pop(self.control_name, None)

        if self._on_close is not None:
            try:
                self._on_close()
            except Exception:
                logger.exception("on_close callback failed for %r", self.control_name)

        for method_name in ("dispose", "close"):
            fn = getattr(self.widget, method_name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    logger.debug(
                        "Widget.%s() failed while closing %r",
                        method_name,
                        self.control_name,
                        exc_info=True,
                    )

    def close(self) -> None:
        """Dispose the hosted widget and delete the Maya ``workspaceControl``."""
        current = _ACTIVE_DOCKS.get(self.control_name)
        if current is not None and current is not self:
            return
        self._release_widget()
        try:
            from maya import cmds

            if cmds.workspaceControl(self.control_name, query=True, exists=True):
                cmds.deleteUI(self.control_name, control=True)
        except Exception:
            logger.debug(
                "Failed to delete Maya workspaceControl %r", self.control_name, exc_info=True
            )


def dock_webview(
    control_name: str,
    title: str,
    *,
    frontend: Any = None,
    url: Optional[str] = None,
    html: Optional[str] = None,
    area: str = "right",
    tab_to_control: Optional[Tuple[str, int]] = None,
    initial_width: int = 420,
    initial_height: int = 640,
    debug: bool = False,
    api: Any = None,
    on_close: Optional[Callable[[], Any]] = None,
    **webview_kwargs: Any,
) -> MayaWorkspaceDock:
    """Create a Core ``QtWebView`` and dock it natively into Maya in one call."""
    from .frontend import show_frontend

    return show_frontend(
        control_name,
        title=title,
        frontend=frontend,
        url=url,
        html="" if frontend is None and url is None and html is None else html,
        api=api,
        area=area,
        tab_to_control=tab_to_control,
        initial_width=initial_width,
        initial_height=initial_height,
        debug=debug,
        on_close=on_close,
        **webview_kwargs,
    )
