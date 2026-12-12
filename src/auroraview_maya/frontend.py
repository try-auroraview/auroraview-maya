"""Mount an existing frontend and its business API in Maya's UI thread."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Tuple
from urllib.parse import quote

from auroraview.integration.qt.widgets import embed_in_widget
from auroraview.utils.file_protocol import get_auroraview_entry_url

from ._execution import create_runtime
from .docking import MayaWorkspaceDock
from .qt_utils import find_maya_widget


def _content(frontend: Any, url: Optional[str], html: Optional[str]) -> Dict[str, Any]:
    if sum(value is not None for value in (frontend, url, html)) != 1:
        raise ValueError("Provide exactly one of frontend, url or html.")
    if frontend is not None:
        path = Path(frontend).expanduser().resolve()
        if path.is_dir():
            path = path / "index.html"
        if not path.is_file() or path.suffix.lower() not in (".html", ".htm"):
            raise ValueError("Frontend must be an HTML file or a directory containing index.html.")
        return {
            "url": get_auroraview_entry_url(quote(path.name)),
            "asset_root": str(path.parent),
        }
    return {"url": url} if url is not None else {"html": html}


def _bindings(
    bindings: Optional[Mapping[str, Callable[..., Any]]],
) -> Dict[str, Callable[..., Any]]:
    result = dict(bindings or {})
    if any(
        not isinstance(name, str) or not name.strip() or not callable(fn)
        for name, fn in result.items()
    ):
        raise ValueError("Bindings must map non-empty method names to callables.")
    return result


def _create_view(
    parent: Any,
    options: Dict[str, Any],
    api: Any,
    bindings: Mapping[str, Callable[..., Any]],
    executor: Any,
) -> Any:
    from auroraview import QtWebView

    view = QtWebView(parent=parent, **options)
    try:
        view.set_call_dispatcher(executor.submit)
        if api is not None:
            view.bind_api(api)
        for name, callback in bindings.items():
            view.bind_call(name, callback)
    except Exception:
        view.close()
        raise
    return view


def create_frontend(
    *,
    parent: Any,
    frontend: Any = None,
    url: Optional[str] = None,
    html: Optional[str] = None,
    api: Any = None,
    bindings: Optional[Mapping[str, Callable[..., Any]]] = None,
    debug: bool = False,
    executor: Any = None,
    **options: Any,
) -> Any:
    """Return an unshown Core QtWebView owned by an existing Maya widget.

    Use this when the caller must connect navigation or disposal signals before
    first show. The caller owns layout insertion, showing and closing the child.
    No workspace control, top-level window or additional event loop is created.
    """
    if parent is None or isinstance(parent, str):
        raise ValueError("parent must be an existing Maya QWidget.")
    calls = _bindings(bindings)
    view_options = dict(options, **_content(frontend, url, html))
    view_options["dev_tools"] = debug
    runtime = executor if executor is not None else create_runtime()

    def create() -> Any:
        from . import register

        register()
        return _create_view(parent, view_options, api, calls, runtime)

    return runtime.call(create)


def show_frontend(
    control_name: str,
    *,
    frontend: Any = None,
    url: Optional[str] = None,
    html: Optional[str] = None,
    api: Any = None,
    bindings: Optional[Mapping[str, Callable[..., Any]]] = None,
    title: str = "AuroraView",
    area: str = "right",
    tab_to_control: Optional[Tuple[str, int]] = None,
    initial_width: int = 420,
    initial_height: int = 640,
    retain: bool = False,
    debug: bool = False,
    on_close: Optional[Callable[[], Any]] = None,
    executor: Any = None,
    **options: Any,
) -> MayaWorkspaceDock:
    """Show a built frontend or development URL in a native Maya dock.

    Public methods of ``api`` are available through ``auroraview.api``;
    explicit ``bindings`` use ``auroraview.call(name, params)``. Reopening the
    same control name replaces and disposes the previous view.
    """
    if not isinstance(control_name, str) or not control_name.strip():
        raise ValueError("control_name must be a non-empty string.")
    content = _content(frontend, url, html)
    calls = _bindings(bindings)
    view_options = dict(options, **content)
    view_options["dev_tools"] = debug
    view_options.setdefault("title", title)
    view_options.setdefault("width", initial_width)
    view_options.setdefault("height", initial_height)

    runtime = executor if executor is not None else create_runtime()

    def mount() -> MayaWorkspaceDock:
        from . import register

        register()
        dock = MayaWorkspaceDock(
            control_name,
            title,
            area=area,
            tab_to_control=tab_to_control,
            initial_width=initial_width,
            initial_height=initial_height,
            retain=retain,
            on_close=on_close,
            widget_factory=lambda parent: _create_view(parent, view_options, api, calls, runtime),
            executor=runtime,
        )
        return dock.show()

    return runtime.call(mount)


def embed_frontend(
    target: Any,
    *,
    frontend: Any = None,
    url: Optional[str] = None,
    html: Optional[str] = None,
    api: Any = None,
    bindings: Optional[Mapping[str, Callable[..., Any]]] = None,
    debug: bool = False,
    executor: Any = None,
    **options: Any,
) -> Any:
    """Embed an existing frontend in a QWidget or a named Maya control.

    Returns Core's QtWebView; its ``emit`` and ``close`` methods retain their
    usual contracts. This function creates no application or event loop.
    """
    content = _content(frontend, url, html)
    calls = _bindings(bindings)
    view_options = dict(options, **content)
    view_options["dev_tools"] = debug

    runtime = executor if executor is not None else create_runtime()

    def mount() -> Any:
        from . import register

        register()
        parent = find_maya_widget(target) if isinstance(target, str) else target
        if parent is None:
            raise LookupError("The target Maya control is unavailable.")
        view = _create_view(parent, view_options, api, calls, runtime)
        try:
            return embed_in_widget(parent, webview=view)
        except Exception:
            view.close()
            raise

    return runtime.call(mount)
