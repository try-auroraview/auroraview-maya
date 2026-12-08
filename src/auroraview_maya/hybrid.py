# -*- coding: utf-8 -*-
"""Hybrid Qt <-> AuroraView embedding and live QObject bidirectional bridge.

Enables two complementary native-Maya workflows:

1. **Embed AuroraView inside any existing Qt widget or Maya control**:
   ``embed_in_widget()`` and ``embed_in_maya_control()`` mount a Core
   ``QtWebView`` cleanly inside a user-authored ``QWidget``, ``QDialog``,
   ``QSplitter``, ``QTabWidget``, or native Maya control.
2. **Bind live Qt ``QObject`` / ``QWidget`` instances to the WebView bridge**:
   ``QtObjectBridge`` exposes live Qt properties, public methods/slots, and Qt
   signals directly to JavaScript (``qt.list_objects``, ``qt.get_property``,
   ``qt.set_property``, ``qt.invoke``) and pushes live ``qt.signal`` events back
   to the WebView whenever a native Qt control changes—with re-entrancy guards
   so Qt <-> WebView two-way sync never infinite-loops.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from .qt_utils import find_maya_widget, get_maya_theme_tokens

logger = logging.getLogger(__name__)

__all__ = [
    "MayaHybridPanel",
    "QtObjectBridge",
    "embed_in_maya_control",
    "embed_in_widget",
]

_DEFAULT_WIDGET_SIGNALS: Tuple[str, ...] = (
    "valueChanged",
    "textChanged",
    "toggled",
    "currentTextChanged",
    "currentIndexChanged",
    "clicked",
    "stateChanged",
)

_COMMON_PROPERTY_PAIRS: Tuple[Tuple[str, str, str], ...] = (
    ("value", "value", "setValue"),
    ("text", "text", "setText"),
    ("checked", "isChecked", "setChecked"),
    ("currentText", "currentText", "setCurrentText"),
    ("currentIndex", "currentIndex", "setCurrentIndex"),
    ("enabled", "isEnabled", "setEnabled"),
    ("visible", "isVisible", "setVisible"),
    ("minimum", "minimum", "setMinimum"),
    ("maximum", "maximum", "setMaximum"),
    ("title", "title", "setTitle"),
)


def _json_safe(value: Any) -> Any:
    """Convert common Qt/Python values into JSON-serializable primitives."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)


class _BoundQtEntry:
    """Internal descriptor for a single live Qt object registered on a bridge."""

    def __init__(
        self,
        object_id: str,
        target: Any,
        *,
        properties: Optional[Sequence[str]] = None,
        methods: Optional[Sequence[str]] = None,
        signals: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
    ) -> None:
        self.object_id = object_id
        self.target = target
        self.label = label or object_id
        self.class_name = type(target).__name__
        self.properties = (
            list(properties) if properties is not None else self._discover_properties(target)
        )
        self.methods = list(methods) if methods is not None else []
        self.signal_names = list(signals) if signals is not None else self._discover_signals(target)
        self.connections: List[Tuple[Any, Callable[..., Any]]] = []

    @staticmethod
    def _discover_properties(target: Any) -> List[str]:
        found: List[str] = []
        for prop_name, getter_name, _setter_name in _COMMON_PROPERTY_PAIRS:
            if callable(getattr(target, getter_name, None)):
                found.append(prop_name)
        return found

    @staticmethod
    def _discover_signals(target: Any) -> List[str]:
        found: List[str] = []
        for sig_name in _DEFAULT_WIDGET_SIGNALS:
            sig = getattr(target, sig_name, None)
            if sig is not None and callable(getattr(sig, "connect", None)):
                found.append(sig_name)
        return found

    def read_property(self, name: str) -> Any:
        if name not in self.properties:
            raise KeyError("Property {!r} is not exposed".format(name))
        for prop_name, getter_name, _setter_name in _COMMON_PROPERTY_PAIRS:
            if prop_name == name and callable(getattr(self.target, getter_name, None)):
                return _json_safe(getattr(self.target, getter_name)())
        if hasattr(self.target, "property") and callable(self.target.property):
            val = self.target.property(name)
            if val is not None:
                return _json_safe(val)
        if hasattr(self.target, name):
            attr = getattr(self.target, name)
            return _json_safe(attr() if callable(attr) else attr)
        raise KeyError("Property {!r} not found on Qt object {!r}".format(name, self.object_id))

    def write_property(self, name: str, value: Any) -> Any:
        if name not in self.properties:
            raise KeyError("Property {!r} is not exposed".format(name))
        for prop_name, _getter_name, setter_name in _COMMON_PROPERTY_PAIRS:
            if prop_name == name and callable(getattr(self.target, setter_name, None)):
                getattr(self.target, setter_name)(value)
                return self.read_property(name)
        if hasattr(self.target, "setProperty") and callable(self.target.setProperty):
            self.target.setProperty(name, value)
            return _json_safe(value)
        if hasattr(self.target, name):
            setattr(self.target, name, value)
            return _json_safe(value)
        raise KeyError(
            "Writable property {!r} not found on Qt object {!r}".format(name, self.object_id)
        )

    def snapshot(self) -> Dict[str, Any]:
        values: Dict[str, Any] = {}
        for prop in self.properties:
            try:
                values[prop] = self.read_property(prop)
            except Exception:
                values[prop] = None
        return {
            "id": self.object_id,
            "label": self.label,
            "class_name": self.class_name,
            "properties": list(self.properties),
            "values": values,
            "methods": list(self.methods),
            "signals": list(self.signal_names),
        }


class QtObjectBridge:
    """Bidirectional bridge between live Qt ``QObject`` / ``QWidget`` instances and AuroraView.

    Registers RPC endpoints under the ``qt`` namespace on a ``QtWebView`` (or
    any AuroraView-compatible view implementing ``bind_call`` and ``emit``):

    - ``qt.list_objects`` -> snapshots of all bound Qt objects & current values
    - ``qt.get_property`` -> read a property from a bound Qt object
    - ``qt.set_property`` -> write a property on a bound Qt object (loop-safe)
    - ``qt.invoke`` -> call an allowlisted method/slot on a bound Qt object

    Whenever a bound Qt widget emits one of its connected signals, the bridge
    pushes a ``qt.signal`` event (with ``object_id``, ``signal``, ``args``, and
    updated ``values``) to the WebView.
    """

    def __init__(self, webview: Any = None, *, namespace: str = "qt") -> None:
        self._webview = webview
        self._namespace = namespace
        self._objects: Dict[str, _BoundQtEntry] = {}
        self._syncing: Dict[str, int] = {}
        self._signal_listeners: List[Callable[[Dict[str, Any]], Any]] = []
        self._bound_to_webview = False
        self._disposed = False
        if webview is not None:
            self.attach(webview)

    def attach(self, webview: Any) -> "QtObjectBridge":
        """Register ``qt.*`` RPC handlers on ``webview``."""
        if self._disposed:
            raise RuntimeError("Cannot attach a disposed QtObjectBridge.")
        if self._bound_to_webview:
            if self._webview is not webview:
                raise ValueError("A QtObjectBridge belongs to one WebView.")
            return self
        self._webview = webview
        bind_call = getattr(webview, "bind_call", None)
        if callable(bind_call):
            ns = self._namespace
            bind_call("{}.list_objects".format(ns), self._rpc_list_objects)
            bind_call("{}.get_property".format(ns), self._rpc_get_property)
            bind_call("{}.set_property".format(ns), self._rpc_set_property)
            bind_call("{}.invoke".format(ns), self._rpc_invoke)
            self._bound_to_webview = True
        return self

    def on_signal(self, listener: Callable[[Dict[str, Any]], Any]) -> None:
        """Register an optional Python-side observer for bridged Qt signal payloads."""
        self._signal_listeners.append(listener)

    def bind(
        self,
        object_id: str,
        target: Any,
        *,
        properties: Optional[Sequence[str]] = None,
        methods: Optional[Sequence[str]] = None,
        signals: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Bind a live Qt ``QObject`` / ``QWidget`` under ``object_id``."""
        if self._disposed:
            raise RuntimeError("Cannot bind objects on a disposed QtObjectBridge.")
        if not object_id:
            raise ValueError("object_id must be a non-empty string.")
        if object_id in self._objects:
            self.unbind(object_id)

        entry = _BoundQtEntry(
            object_id,
            target,
            properties=properties,
            methods=methods,
            signals=signals,
            label=label,
        )
        for sig_name in entry.signal_names:
            sig = getattr(target, sig_name, None)
            if sig is None or not callable(getattr(sig, "connect", None)):
                continue

            def _make_slot(oid: str, sname: str) -> Callable[..., Any]:
                def _slot(*args: Any) -> None:
                    self._handle_qt_signal(oid, sname, args)

                return _slot

            slot = _make_slot(object_id, sig_name)
            try:
                sig.connect(slot)
                entry.connections.append((sig, slot))
            except Exception:
                logger.debug(
                    "Could not connect Qt signal %s.%s", object_id, sig_name, exc_info=True
                )

        self._objects[object_id] = entry
        return entry.snapshot()

    def unbind(self, object_id: str) -> bool:
        """Disconnect signals and remove ``object_id`` from the bridge."""
        entry = self._objects.pop(object_id, None)
        if entry is None:
            return False
        for sig, slot in entry.connections:
            try:
                sig.disconnect(slot)
            except Exception:
                pass
        entry.connections.clear()
        return True

    def list_objects(self) -> List[Dict[str, Any]]:
        """Return snapshots of all currently bound Qt objects."""
        return [entry.snapshot() for entry in self._objects.values()]

    def get_property(self, object_id: str, name: str) -> Any:
        """Read a property from a bound Qt object."""
        entry = self._require(object_id)
        return entry.read_property(name)

    def set_property(self, object_id: str, name: str, value: Any) -> Dict[str, Any]:
        """Write a property on a bound Qt object with loop-prevention guard."""
        entry = self._require(object_id)
        self._syncing[object_id] = self._syncing.get(object_id, 0) + 1
        try:
            updated = entry.write_property(name, value)
        finally:
            remaining = self._syncing.get(object_id, 1) - 1
            if remaining <= 0:
                self._syncing.pop(object_id, None)
            else:
                self._syncing[object_id] = remaining
        return {
            "ok": True,
            "object_id": object_id,
            "property": name,
            "value": updated,
            "snapshot": entry.snapshot(),
        }

    def invoke(
        self,
        object_id: str,
        method: str,
        args: Optional[Iterable[Any]] = None,
    ) -> Dict[str, Any]:
        """Invoke an allowlisted method/slot on a bound Qt object."""
        entry = self._require(object_id)
        if method not in entry.methods:
            raise PermissionError(
                "Method {!r} is not exposed on Qt object {!r}".format(method, object_id)
            )
        fn = getattr(entry.target, method, None)
        if not callable(fn):
            raise AttributeError(
                "Method {!r} is not callable on Qt object {!r}".format(method, object_id)
            )
        call_args = list(args) if args is not None else []
        result = fn(*call_args)
        return {
            "ok": True,
            "object_id": object_id,
            "method": method,
            "result": _json_safe(result),
            "snapshot": entry.snapshot(),
        }

    def dispose(self) -> None:
        """Disconnect all bridged Qt signals and clear object references."""
        for oid in list(self._objects.keys()):
            self.unbind(oid)
        self._signal_listeners.clear()
        self._disposed = True

    def _require(self, object_id: str) -> _BoundQtEntry:
        entry = self._objects.get(object_id)
        if entry is None:
            raise KeyError("Unknown bridged Qt object {!r}".format(object_id))
        return entry

    def _handle_qt_signal(self, object_id: str, signal_name: str, args: Tuple[Any, ...]) -> None:
        if self._syncing.get(object_id, 0) > 0:
            return
        entry = self._objects.get(object_id)
        if entry is None:
            return
        payload: Dict[str, Any] = {
            "object_id": object_id,
            "label": entry.label,
            "class_name": entry.class_name,
            "signal": signal_name,
            "args": [_json_safe(item) for item in args],
            "values": entry.snapshot()["values"],
        }
        emit = getattr(self._webview, "emit", None)
        if callable(emit):
            try:
                emit("{}.signal".format(self._namespace), payload)
            except Exception:
                logger.debug("Failed to emit Qt signal event to WebView", exc_info=True)
        for listener in list(self._signal_listeners):
            try:
                listener(payload)
            except Exception:
                logger.debug("QtObjectBridge listener failed", exc_info=True)

    # RPC adapters supporting both dict-payload and positional styles.
    def _rpc_list_objects(self, _params: Any = None) -> Dict[str, Any]:
        return {"ok": True, "objects": self.list_objects()}

    @staticmethod
    def _payload(params: Optional[Dict[str, Any]], kwargs: Dict[str, Any]) -> Dict[str, Any]:
        if params is not None and kwargs:
            raise TypeError("Use either a payload or keyword arguments.")
        return dict(params if params is not None else kwargs)

    def _rpc_get_property(
        self, params: Optional[Dict[str, Any]] = None, **kwargs: Any
    ) -> Dict[str, Any]:
        data = self._payload(params, kwargs)
        oid = str(data["object_id"])
        name = str(data["property"])
        return {
            "ok": True,
            "object_id": oid,
            "property": name,
            "value": self.get_property(oid, name),
        }

    def _rpc_set_property(
        self, params: Optional[Dict[str, Any]] = None, **kwargs: Any
    ) -> Dict[str, Any]:
        data = self._payload(params, kwargs)
        return self.set_property(str(data["object_id"]), str(data["property"]), data.get("value"))

    def _rpc_invoke(self, params: Optional[Dict[str, Any]] = None, **kwargs: Any) -> Dict[str, Any]:
        data = self._payload(params, kwargs)
        return self.invoke(str(data["object_id"]), str(data["method"]), data.get("args"))


def embed_in_widget(
    target_widget: Any,
    *,
    url: Optional[str] = None,
    html: Optional[str] = None,
    webview: Any = None,
    margins: int = 0,
    debug: bool = False,
    api: Any = None,
    **webview_kwargs: Any,
) -> Any:
    """Embed a Core ``QtWebView`` directly inside any existing Qt ``QWidget``.

    If ``target_widget`` has no layout yet, a ``QVBoxLayout`` is created on it.
    Returns the mounted ``QtWebView`` instance.
    """
    if hasattr(target_widget, "winId"):
        try:
            target_widget.winId()
        except Exception:
            pass

    if webview is None:
        from auroraview import QtWebView

        webview = QtWebView(
            parent=target_widget,
            url=url,
            html=html,
            dev_tools=debug,
            **webview_kwargs,
        )
    elif hasattr(webview, "setParent"):
        parent_fn = getattr(webview, "parent", None)
        current_parent = parent_fn() if callable(parent_fn) else None
        if current_parent is not target_widget:
            webview.setParent(target_widget)

    if api is not None and hasattr(webview, "bind_api"):
        webview.bind_api(api)

    layout = target_widget.layout()
    if layout is None:
        from qtpy.QtWidgets import QVBoxLayout

        layout = QVBoxLayout(target_widget)
    try:
        layout.setContentsMargins(margins, margins, margins, margins)
        layout.setSpacing(0)
    except Exception:
        pass
    layout.addWidget(webview)
    if hasattr(webview, "show"):
        webview.show()
    return webview


def embed_in_maya_control(
    control_name: str,
    *,
    url: Optional[str] = None,
    html: Optional[str] = None,
    webview: Any = None,
    margins: int = 0,
    debug: bool = False,
    api: Any = None,
    **webview_kwargs: Any,
) -> Any:
    """Find a native Maya UI control by name and embed an AuroraView ``QtWebView`` inside it."""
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
        **webview_kwargs,
    )


class MayaHybridPanel:
    """Composite Qt + AuroraView panel combining native Qt controls and embedded WebViews.

    Constructs a real Qt ``QWidget`` containing a ``QSplitter``: one pane holds
    native Qt widgets (authored with PySide2/PySide6 or wrapped from Maya), and
    the other pane embeds a Core ``QtWebView``. A ``QtObjectBridge`` is wired
    automatically so native Qt widgets and the WebView stay in live two-way sync.
    """

    def __init__(
        self,
        *,
        parent: Any = None,
        orientation: str = "vertical",
        url: Optional[str] = None,
        html: Optional[str] = None,
        webview: Any = None,
        debug: bool = False,
        api: Any = None,
        split_sizes: Tuple[int, int] = (240, 420),
        **webview_kwargs: Any,
    ) -> None:
        from qtpy.QtCore import Qt
        from qtpy.QtWidgets import QSplitter, QVBoxLayout, QWidget

        self.root = QWidget(parent)
        self.root.setObjectName("AuroraViewMayaHybridPanel")
        root_layout = QVBoxLayout(self.root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        qt_orient = Qt.Horizontal if orientation == "horizontal" else Qt.Vertical
        self.splitter = QSplitter(qt_orient, self.root)
        root_layout.addWidget(self.splitter)

        self.qt_pane = QWidget(self.splitter)
        self.qt_pane.setObjectName("AuroraViewNativeQtPane")
        self.qt_layout = QVBoxLayout(self.qt_pane)
        self.qt_layout.setContentsMargins(8, 8, 8, 8)
        self.qt_layout.setSpacing(6)

        self.web_pane = QWidget(self.splitter)
        self.web_pane.setObjectName("AuroraViewEmbeddedWebPane")
        self.webview = embed_in_widget(
            self.web_pane,
            url=url,
            html=html,
            webview=webview,
            margins=0,
            debug=debug,
            api=api,
            **webview_kwargs,
        )

        self.splitter.addWidget(self.qt_pane)
        self.splitter.addWidget(self.web_pane)
        self.splitter.setSizes(list(split_sizes))

        self.bridge = QtObjectBridge(self.webview)
        self.theme_tokens = get_maya_theme_tokens(self.root)

    def add_qt_widget(
        self,
        object_id: str,
        widget: Any,
        *,
        properties: Optional[Sequence[str]] = None,
        methods: Optional[Sequence[str]] = None,
        signals: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
        add_to_layout: bool = True,
    ) -> Dict[str, Any]:
        """Add a native Qt widget to the Qt pane and bind it to ``self.bridge``."""
        if add_to_layout:
            self.qt_layout.addWidget(widget)
        return self.bridge.bind(
            object_id,
            widget,
            properties=properties,
            methods=methods,
            signals=signals,
            label=label,
        )

    def bind_qt_object(
        self,
        object_id: str,
        target: Any,
        *,
        properties: Optional[Sequence[str]] = None,
        methods: Optional[Sequence[str]] = None,
        signals: Optional[Sequence[str]] = None,
        label: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Bind any external Qt ``QObject`` / ``QWidget`` without reparenting it."""
        return self.bridge.bind(
            object_id,
            target,
            properties=properties,
            methods=methods,
            signals=signals,
            label=label,
        )

    def dispose(self) -> None:
        """Disconnect bridged Qt signals and close the embedded WebView."""
        self.bridge.dispose()
        close_fn = getattr(self.webview, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception:
                pass
