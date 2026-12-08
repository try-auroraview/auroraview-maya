# Native acceptance

Validated on Windows with Maya 2026.3.4, its Python 3.11.9 and PySide6 6.5.3.
The fixture used paired candidate Core Python source, the public Core 0.5.11
Windows native extension, the candidate runtime executable and the candidate
sidecarkit `cp37-abi3` wheel. This is source/native integration evidence, not
a newly published Core wheel or a complete Maya version matrix.

The real host passed:

- Twenty worker requests and browser RPC executed on Maya's owner thread.
- An expired queued request never ran after Maya resumed processing events.
- The browser wrote and read a real QSpinBox property through `qt.*` RPC.
- Native workspace-control close released the WebView, bridge RPC bindings
  and scriptJobs. Reopening ignored the old session's close callback.
- Worker-initiated close used the same cleanup. A borrowed QWidget survived
  container deletion and recovered its original parent.
- Terminating the runtime child triggered guardian recovery. Calls after
  recovery reached the same Maya thread; shutdown stopped the endpoint.
- All five sidecarkit extension checks passed inside Maya's interpreter.

Native close exposed a gap that mocks alone had missed: Maya can delete the
Qt container without calling `workspaceControl.closeCommand`. The shared Core
Qt lifetime observer now releases resources before child destruction as well
as on close, and a regression test covers that path.

## Reproduce

Use a dedicated Maya session through the project DCC-MCP development route.
Attach the checkout with package prefix `scripts.native_acceptance` and keep
`reload_before=False` between probe phases. Use `reload` mode to update the
probe while retaining fixture state; do not purge it during acceptance.

1. Call `configure(core_source, dependencies)` once with the paired Core
   checkout and an isolated directory containing the native wheel and QtPy.
   Record `environment()` and `window_binding()` locally.
2. Observe the exact window with dcc-cua, then call `start_panel()` and inspect
   `panel_status()`. The browser must report the owner thread and value 37.
3. Call `native_close_panel()`, then inspect `panel_status()` after Maya returns
   to its event loop. Run `reopen_panel()` and `close_panel_worker()`.
4. Run `close_borrowed_panel()` and, in a later call, `verify_borrowed_panel()`.
5. Run `start_threads()`, `deadline_probe()`, `start_sidecar(executable)` and
   `sidecarkit_probe(test_source)`. Poll `status()` without blocking Maya's thread.
6. Call `finish()` after the workers complete. It asserts the results and
   releases the fixture's execution session.

Keep raw screenshots, process identities and machine paths outside the tracked
tree. Python 3.7.9 source and installed-wheel checks are separate from this
Maya 2026 run; they do not certify a Python 3.7 Maya host.
