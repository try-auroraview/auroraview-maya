"""Optional host RPC endpoint and sidecar for an explicitly owned Maya session."""

from __future__ import annotations

from typing import Any, Callable, Mapping

from auroraview.runtime import ResourceScope, RuntimeServer, SidecarProcess

from ._execution import create_runtime


class MayaRuntime:
    """Expose named business operations; Maya execution stays in this process."""

    def __init__(self, methods: Mapping[str, Callable[..., Any]]) -> None:
        self.execution = create_runtime()
        self.server = RuntimeServer(self.execution, methods)
        self._scope = ResourceScope()
        self._scope.add(self.execution.close)
        self._scope.add(self.server.close)

    def start(self) -> Any:
        return self.server.start()

    def start_sidecar(self, executable: str) -> Any:
        sidecar = SidecarProcess(executable, self.start())
        self._scope.add(sidecar.close)
        return sidecar.start()

    def add_cleanup(self, callback: Callable[[], Any]) -> None:
        """Own a panel or subscription; clean it up before closing execution."""
        self._scope.add(callback)

    def close(self) -> None:
        self._scope.close()

    def __enter__(self) -> "MayaRuntime":
        self.start()
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()
