# -*- coding: utf-8 -*-
"""Maya scene event synchronization and atomic undo helpers.

Provides leak-free ``maya.cmds.scriptJob`` management with deferred coalescing
and an ``undoInfo`` chunk context manager so multi-step AuroraView actions undo
in a single ``Ctrl+Z`` inside Maya.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

from auroraview.runtime import on_host_thread as on_owner

from ._execution import create_runtime

logger = logging.getLogger(__name__)

__all__ = ["MayaScriptJobManager", "maya_undo_chunk"]


@contextmanager
def maya_undo_chunk(name: str = "AuroraViewAction") -> Iterator[None]:
    """Group Maya commands inside a single undoable chunk.

    Safe to call when ``maya.cmds`` is unavailable (acts as a no-op).
    """
    try:
        from maya import cmds
    except ImportError:
        yield
        return

    if not create_runtime().is_host_thread():
        raise RuntimeError("The undo chunk body must execute on Maya's owner thread")

    opened = False
    try:
        cmds.undoInfo(openChunk=True, chunkName=name)
        opened = True
    except Exception:
        logger.debug("Failed to open Maya undo chunk %r", name, exc_info=True)

    try:
        yield
    finally:
        if opened:
            try:
                cmds.undoInfo(closeChunk=True)
            except Exception:
                logger.debug("Failed to close Maya undo chunk %r", name, exc_info=True)


class MayaScriptJobManager:
    """Lifecycle-managed Maya ``scriptJob`` registry with deferred coalescing.

    Multiple rapid Maya events (for example, marquee-selecting 50 objects or
    undoing a multi-node edit) are coalesced into a single deferred callback
    per event name so the WebView UI never floods Maya's main thread.
    """

    def __init__(self, parent_control: Optional[str] = None, *, executor: Any = None) -> None:
        self._executor = executor if executor is not None else create_runtime()
        self._owns_executor = executor is None
        self._parent_control = parent_control
        self._job_ids: List[int] = []
        self._event_jobs: Dict[str, Tuple[int, bool]] = {}
        self._pending_events: Set[str] = set()
        self._callbacks: Dict[str, List[Callable[[str], Any]]] = {}
        self._disposed = False

    @property
    def job_ids(self) -> List[int]:
        """Return a snapshot of active Maya ``scriptJob`` IDs."""
        return list(self._job_ids)

    @property
    def is_disposed(self) -> bool:
        """Whether this manager has been disposed."""
        return self._disposed

    @on_owner
    def watch(
        self,
        event_name: str,
        callback: Callable[[str], Any],
        *,
        coalesce: bool = True,
    ) -> int:
        """Register a Maya ``scriptJob`` for ``event_name`` and return its job ID."""
        if self._disposed:
            raise RuntimeError("Cannot register a scriptJob on a disposed MayaScriptJobManager.")
        from maya import cmds

        existing = self._event_jobs.get(event_name)
        if existing is not None:
            if existing[1] != coalesce:
                raise ValueError("An event must use one coalescing policy.")
            callbacks = self._callbacks[event_name]
            if callback not in callbacks:
                callbacks.append(callback)
            return existing[0]

        def _handler() -> None:
            if self._disposed:
                return
            if not coalesce:
                self._dispatch_event(event_name)
                return
            if event_name in self._pending_events:
                return
            self._pending_events.add(event_name)
            try:
                self._executor.submit(lambda: self._flush_event(event_name))
            except Exception:
                self._pending_events.discard(event_name)
                raise

        kwargs: Dict[str, Any] = {"event": [event_name, _handler]}
        if self._parent_control:
            kwargs["parent"] = self._parent_control
        job_id = int(cmds.scriptJob(**kwargs))
        self._callbacks[event_name] = [callback]
        self._event_jobs[event_name] = (job_id, coalesce)
        self._job_ids.append(job_id)
        return job_id

    @on_owner
    def watch_scene_defaults(
        self,
        callback: Callable[[str], Any],
        *,
        include_time: bool = False,
    ) -> List[int]:
        """Watch standard Maya scene mutation events with a single callback."""
        events = [
            "SelectionChanged",
            "DagObjectCreated",
            "NameChanged",
            "Undo",
            "Redo",
            "SceneOpened",
            "NewSceneOpened",
        ]
        if include_time:
            events.append("timeChanged")
        return [self.watch(evt, callback) for evt in events]

    @on_owner
    def _flush_event(self, event_name: str) -> None:
        self._pending_events.discard(event_name)
        if not self._disposed:
            self._dispatch_event(event_name)

    def _dispatch_event(self, event_name: str) -> None:
        for cb in list(self._callbacks.get(event_name, ())):
            try:
                cb(event_name)
            except Exception:
                logger.exception("Maya scriptJob callback failed for event %r", event_name)

    def kill_all(self) -> int:
        """Kill all managed ``scriptJob`` instances and mark this manager disposed."""
        if self._disposed:
            return 0
        return self._executor.call(self._kill_all)

    def _kill_all(self) -> int:
        self._disposed = True
        self._pending_events.clear()
        self._callbacks.clear()
        self._event_jobs.clear()
        killed = 0
        if not self._job_ids:
            return 0
        try:
            from maya import cmds
        except ImportError:
            self._job_ids.clear()
            return 0

        for job_id in list(self._job_ids):
            try:
                if cmds.scriptJob(exists=job_id):
                    cmds.scriptJob(kill=job_id, force=True)
                    killed += 1
            except Exception:
                logger.debug("Failed to kill Maya scriptJob %s", job_id, exc_info=True)
        self._job_ids.clear()
        if self._owns_executor:
            self._executor.close()
        return killed
