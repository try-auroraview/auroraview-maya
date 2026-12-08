# Host ownership and optional sidecar

Maya owns its SDK objects and UI thread. Core owns shared Qt behavior, execution
sessions and transport. `show_frontend()` and `embed_frontend()` create views on
the Maya owner thread; dock methods follow the same rule when called by a worker.

`MayaWorkspaceDock.add_cleanup()` associates a bridge or a script-job manager
with the panel. Native close, explicit close and failed creation release the
same resource scope. A reopened panel has a fresh scope; callbacks from its old
scope cannot close the new view. `owns_widget=False` preserves a borrowed widget
and restores its parent before the dock's native container is deleted.

The shared implementation of `QtObjectBridge`, `HybridPanel`, widget embedding
and Qt appearance lives in Core. Existing Maya import paths forward to those
implementations. Properties have explicit read/write behavior, bridge namespaces
are exclusive within a view, and disposal removes the bridge's own RPC bindings.

## Optional process separation

Use `MayaRuntime` for a small explicit set of business operations:

```python
import os
from auroraview_maya import MayaRuntime

def selection():
    from maya import cmds
    return cmds.ls(selection=True, long=True)

runtime = MayaRuntime({"scene.selection": selection})
endpoint = runtime.start_sidecar(os.environ["AURORAVIEW_RUNTIME_EXE"])

# Multiple panels may share the same bounded host executor and lifetime.
from auroraview_maya import show_frontend
panel = show_frontend("SelectionPanel", html="<h1>Selection</h1>", executor=runtime.execution)
runtime.add_cleanup(panel.close)

# From a client in another process, with this session's endpoint:
from auroraview.runtime import RuntimeClient
result = RuntimeClient(endpoint).call("scene.selection")

# Tie this to plugin/session teardown, on the owning side:
runtime.close()
```

The executable is Core's optional Rust `auroraview-runtime` target. It uses
sidecarkit for supervision; no sidecarkit Python dependency is loaded into Maya.
The transport exchanges JSON, not QWidget pointers or Maya objects. Never log or
persist `endpoint.token`. Startup is explicit and requires no Maya setup script.

A sidecar isolates network work and can restart after a transport crash. SDK
work still waits for Maya's host thread. Queued requests expire without later
side effects; already-running operations cannot be rolled back by a timeout.
Mutations are never automatically retried.

## Compatibility and tests

The historical base host and dispatcher support `auroraview>=0.5.11,<0.6.0`.
The refactored GUI/runtime features require Core with `auroraview.runtime` and
the shared Qt binding APIs. Until that Core change is released, test the paired
Core feature checkout via `AURORAVIEW_CORE_SOURCE`; an older wheel does not
provide those APIs. Do not publish this candidate before coordinating the Core
release and completing native-host acceptance.

`PROVENANCE.json` continues to identify the original extraction. Source tests
verify the unchanged dispatcher extraction separately from current Core feature
contracts; they do not rewrite historical provenance to claim a new origin.

Set `AURORAVIEW_TEST_PYTHON` to an existing interpreter, then run
`vx just check` and `vx just package-check`. These run mocked Maya contracts.
Core's `vx just smoke-runtime-sidecar <executable>` separately exercises real
local IPC and guardian recovery without claiming Maya or Unreal acceptance.
