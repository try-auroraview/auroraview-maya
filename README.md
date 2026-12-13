# AuroraView Maya

An independently maintained Maya host adapter and thread dispatcher, extracted
from the public AuroraView repository with relevant Git history preserved.
This first migration batch is a development candidate, not a published release.

## Dependency boundary

`auroraview` owns RFC0019 `HostAdapter`, `Registry`, `RenderBackend`, the Qt host,
WebView bridge and thread-dispatch contract. This package owns Maya discovery,
version metadata, native docking, Qt object integration, scene subscriptions
and `maya.utils` scheduling. It adds no runtime dependencies
except Core and never vendors Qt, a renderer or a native wheel.

The initial declared compatibility range is `auroraview>=0.5.11,<0.6.0`.
Source checks use an explicit Core feature checkout and preserve the extraction identity in `PROVENANCE.json`. Released baseline wheels certify only the base host/dispatcher contract; shared Qt/runtime features require the corresponding Core release. Version `0.0.0.dev0` reserves no
PyPI release and CI contains no publishing job.

## Explicit activation

```python
from auroraview_maya import MayaDispatcherBackend, MayaHostAdapter, register

register()
# Existing AuroraView factories and APIs remain unchanged.
from auroraview import create_webview
```

Importing `auroraview_maya` does not import `maya.utils`, construct Qt widgets,
register candidates or change global selection. `register()` initializes Core's
builtins, removes only the known bundled Maya dispatcher class/spec, then puts
this implementation into Core's existing Maya dispatcher and host slots.
Calling it again leaves one canonical and no bundled Maya registry entry.
Other DCC registrations remain intact. The bundled implementations and legacy
Core imports remain available during this first opt-in stage; canonical and
legacy classes are intentionally distinct before a later compatibility facade.

## Render an existing frontend

Run inside Maya after installing this package and `auroraview[qt]`. Supply a
built frontend directory with `index.html`, a single HTML file, a development
URL, or inline HTML. Exactly one source is required.

```python
from auroraview_maya import show_frontend

class SceneAPI:
    def selection(self):
        from maya import cmds
        return cmds.ls(selection=True, long=True) or []

dock = show_frontend(
    "StudioTools",
    frontend="path/to/frontend/dist",
    title="Studio tools",
    api=SceneAPI(),
    bindings={"tools.ping": lambda: {"ok": True}},
)
```

From the frontend, after the existing AuroraView bridge is ready:

```javascript
const selection = await window.auroraview.call("api.selection");
const result = await window.auroraview.call("tools.ping");
```

`show_frontend` registers the adapter and creates/binds the view on Maya's UI
thread. It uses Core's asset-root protocol for local HTML, including relative
assets and escaped filenames. Use a relative frontend base (for Vite, `base:
"./"`) and hash routing for a bundled SPA. No local HTTP server is required.
For development, replace `frontend=...` with `url="http://localhost:5173"`.

Use `create_frontend(parent=widget, frontend=path)` to prepare a child for a
layout owned by an existing tool. It registers the adapter on the Maya thread
and returns an unshown QtWebView. Connect navigation signals first, then add
the view to your layout and show it. Close it with its owning tool. To obtain a
typed owner for native docking, call `get_maya_main_window(QtWidgets.QMainWindow)`.

Use `embed_frontend(existing_widget_or_control_name, frontend=..., api=...)`
for an existing Qt layout. Both helpers return the real Core view or native
dock, so `dock.widget.emit("scene.changed", payload)` and `dock.close()` keep
their normal meaning. Reopening the same control name closes the previous
view. Native close and failed mounting release resources. Maya owns the event
loop; these helpers do not create a QApplication or run a second loop.

`QtObjectBridge` exposes explicitly selected Qt properties/methods/signals.
`MayaScriptJobManager` coalesces scene events; dispose it in `on_close` to remove
its jobs. `maya_undo_chunk` groups multi-command changes into one undo step.
See [examples/frontend_panel.py](examples/frontend_panel.py) for custom scene
logic. Long computations and network requests should leave Maya's UI thread;
dispatch scene changes back through `MayaDispatcherBackend`.

The example defaults to the included [prebuilt frontend](examples/frontend/index.html):
run `frontend_panel.show()` inside Maya, or pass your existing `dist` directory.
It loads relative JavaScript modules and CSS and calls a read-only scene API plus
an explicit custom binding. Direct `call("api.method")` also works before the
optional JavaScript method proxies have been published after navigation.
`dock_webview(..., frontend=...)` accepts the same local frontend source.

For real-host acceptance, load [scripts/verify_maya_frontend.py](scripts/verify_maya_frontend.py)
inside Maya, create `session = Session()`, and call `session.probe()` once the
page is visible. A later `session.status()` must contain an `ok: true` report.
Call `session.reopen()`, probe again, then `session.close()`; confirm the scene is
unchanged and both the workspace control and adapter registry entry are removed.
This native check is separate from the mocked CI gates below.

## Runtime and resource ownership

Generic Qt bridges and embedding live in Core. Maya retains its SDK adaptation, native dock ownership and scene subscriptions. The optional Rust runtime uses sidecarkit for process supervision and forwards named operations back to Maya's owner thread. See [runtime design and usage](docs/runtime.md) for the compatibility boundary, cleanup contract and explicit startup.

## Local checks

Use an existing interpreter containing `hatchling` and `ruff`. Supply the Core
checkout as `AURORAVIEW_CORE_SOURCE` and interpreter as `AURORAVIEW_TEST_PYTHON`.

```sh
vx just check
vx just package-check
```

Recipes are portable and contain no developer machine paths. Build and install
checks run without resolving runtime dependencies, then bind the explicit public
Core feature source. CI installs development dependencies into its temporary
runner environment and uses the same recipes.

## Acceptance matrix

| Gate | Coverage | Meaning |
| --- | --- | --- |
| Source/no SDK | Python 3.7+, fake `maya.utils`, both import orders, host metadata, registration replacement | Source contract and scheduling behavior |
| Frontend/no SDK | Source validation, UI-thread construction, API binding, native close/reopen, Qt RPC and scene-job cleanup | Regression coverage with mocked Maya/Qt; not native rendering acceptance |
| Package/no SDK | Wheel + sdist metadata/license/payload and isolated installed-wheel tests | Packaging and installed code, using the paired Core feature source |
| Released Core | Official Core 0.5.11 wheels on Windows, Python 3.7 and 3.12 | CI verifies public wheel hashes, installed adapter/native bytes and the base host/dispatcher tests; shared Qt/runtime acceptance and other versions in the dependency range remain unverified |
| Standalone Sync/Signal | Real Maya 2022/2025 containers, candidate wheel, pinned source Core, native Qt queued signals and Maya API callbacks | Gating host tests; no graphical WebView or interactive idle-loop claim |
| Real Maya | Maya 2022.5.1 / Python 3.7.7 / PySide2 and Maya 2026.3.4 / Python 3.11.9 / PySide6 | Candidate Core 0.5.15 GUI acceptance passes; see [native acceptance](docs/native-acceptance.md). Published-wheel certification remains separate |
| Native bridge | Real Qt/WebView JS return, close/restart, deadlines and late admission | Must use the exact public Core build; prior private joint tests are not a whole-ecosystem release gate |
| Standalone | Same Core API outside Maya, including no-Qt shell | Core acceptance required; not exercised by this package |

The standalone workflow reuses DCC-MCP's `tahv/mayapy` image route, pinned by
digest, with an isolated Maya application directory. It imports the candidate
wheel and fails if the actual Maya/Qt SDK or expected version is unavailable.
No job modifies user startup files or user scenes. The batch host has no
interactive Maya idle loop: `executeDeferred`/scriptJob GUI delivery and
WebView rendering remain separate GUI acceptance checks.

Run the same native checks locally with a supplied mayapy executable:

```sh
vx just native-check /path/to/mayapy --wheel dist/auroraview_maya-0.0.0.dev0-py3-none-any.whl --maya-version 2025 --report native-host-result.json
```

The released-Core job uses a fresh environment and an isolated interpreter,
without a Core source checkout or source-path injection. It disables Core's
automatic WebView warmup and rejects empty or skipped contract suites.
`vx just published-check <core-wheel> <sha256>` runs the same gate when
`AURORAVIEW_TEST_PYTHON` points to an environment containing the public Core and
candidate adapter wheels. This verifies installed APIs, not a real Maya session.

## History and existing references

`migration/commit-map.txt` maps all original main commits to filtered history.
Zero hashes mark pruned commits with no remaining selected-path change. The
`filtered_head` in provenance records the retained state of the original main
tip, including when the tip commit itself has a zero mapping. The filter keeps the Maya dispatcher, its
pre-restructure shared dispatcher predecessor, shared host-adapter source and
MIT license. The initialization commit narrows the shared host source to Maya
and changes only dependency imports and dispatcher identity.

The Core repository's real organization transfer preserves its complete history,
tags, issues and pull requests. This new adapter repository has path-filtered
history with rewritten hashes; it does not inherit GitHub issue numbers or Core
release tags. Existing references remain at
[Core issues](https://github.com/try-auroraview/auroraview/issues) and
[Core releases](https://github.com/try-auroraview/auroraview/releases).
See `PROVENANCE.json` for the public source commit and selected path mapping.
