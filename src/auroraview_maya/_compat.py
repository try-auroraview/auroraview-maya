"""Legacy convenience APIs retained as forwards to the public facade."""

from __future__ import annotations

from typing import Any, Callable, Optional, Tuple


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
) -> Any:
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
