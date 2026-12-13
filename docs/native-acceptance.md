# Native acceptance

Revalidated on 2026-12-09 in two real Windows GUI hosts (`batch=False`):

| Maya | Bundled Python | Qt binding | Core native target |
| --- | --- | --- | --- |
| 2022.5.1 | 3.7.7 | PySide2 5.15.2 | CPython 3.7, without `abi3-py38` |
| 2026.3.4 | 3.11.9 | PySide6 6.5.3 | Python 3.11 |

Both hosts loaded paired candidate Core 0.5.15 Python code and native
extensions, plus the same sidecarkit 0.3.0 C ABI/ctypes wheel
(`py3-none-win_amd64`) from merged sidecarkit revision `b1ba7e0`.
The runtime executable was rebuilt against that same sidecarkit source.
This is candidate source/native integration evidence, not a newly published
Core wheel or a complete Maya version matrix.

Each real host passed:

- Twenty worker requests, ten sidecar RPC requests and browser RPC executed
  on Maya's owner thread. A call after sidecar restart used that same thread.
- An expired queued request never ran after Maya resumed processing events.
- The browser wrote and read a real QSpinBox property through `qt.*` RPC.
- Native workspace-control close released the WebView, bridge RPC bindings
  and scriptJobs. Reopening ignored the old session's close callback.
- Worker-initiated close used the same cleanup. A borrowed QWidget survived
  container deletion and recovered its original parent.
- Terminating the runtime child triggered guardian recovery. Calls after
  recovery reached the same Maya thread; shutdown stopped the endpoint.
- All ten sidecarkit native binding checks passed inside Maya's interpreter,
  including concurrent query/close, lease cleanup and update rollback.
- Runtime shutdown left no acceptance runtime process running.

Native close exposed a gap that mocks alone had missed: Maya can delete the
Qt container without calling `workspaceControl.closeCommand`. The shared Core
Qt lifetime observer now releases resources before child destruction as well
as on close, and a regression test covers that path.

## Reproduce

Use a dedicated Maya session through the project DCC-MCP development route.
Set `MAYA_NO_HOME=1` for this isolated test launch to enter the workspace
directly. Handle the known project plugin's load dialog through exact-window
dcc-cua; do not disable plugin security globally.
Attach the checkout with package prefix `scripts.native_acceptance` and keep
`reload_before=False` between probe phases. Use `reload` mode to update the
probe while retaining fixture state; do not purge it during acceptance.

For Maya 2022, build the Core native module against its bundled Python 3.7
without `abi3-py38`. Specify the bundled Python37 standard library and the
SDK directory containing `python37.lib`; Maya's SDK uses `lib`, whereas
ordinary CPython layouts use `libs` under the interpreter prefix. A PyO3
configuration derived from the bundled interpreter can select that library
directory. Stage the matching native module with isolated Core Python source
so another interpreter's extension cannot shadow it. The sidecarkit C ABI
wheel itself is shared between both interpreter versions.

1. Call `configure(core_source, dependencies)` once with the paired Core
   checkout and an isolated directory containing the native wheel and QtPy.
   Record `environment()` and `window_binding()` locally, including the actual
   loaded native extension's path and version. An interpreter-specific native
   filename can take precedence over a generic `_core.pyd` fixture.
2. Observe the exact window with dcc-cua, then call `start_panel()` and inspect
   `panel_status()`. The browser must report the owner thread and value 37.
3. Call `native_close_panel()`, then inspect `panel_status()` after Maya returns
   to its event loop. Run `reopen_panel()` and `close_panel_worker()`.
4. Run `close_borrowed_panel()` and, in a later call, `verify_borrowed_panel()`.
5. Run `start_threads()`, `deadline_probe()`, `start_sidecar(executable)` and
   `sidecarkit_probe(test_source)`. Poll `status()` without blocking Maya's thread.
6. Call `finish()` after the workers complete. It asserts the results and
   releases the fixture's execution session.

Keep raw screenshots, process identities, build configurations, binary hashes
and machine paths outside the tracked tree. These GUI results cover only the
host versions listed above. Source and installed-wheel checks, and standalone
Sync/Signal CI, remain separate from graphical host acceptance.
