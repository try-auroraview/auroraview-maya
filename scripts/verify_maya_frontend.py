"""Real Maya acceptance for a prebuilt frontend; run on Maya's UI thread.

Load this file with importlib, then create Session(), call probe() after the
page appears, inspect status(), reopen() and repeat, and finally close().
No scene mutation or event loop is created. Mocked CI does not run this script.
"""

from pathlib import Path


def scene_state():
    from maya import cmds

    return {
        "file": cmds.file(query=True, sceneName=True),
        "modified": cmds.file(query=True, modified=True),
        "selection": cmds.ls(selection=True, long=True) or [],
        "nodes": sorted(cmds.ls(long=True) or []),
    }


def assert_ui_thread():
    from qtpy.QtCore import QThread
    from qtpy.QtWidgets import QApplication

    if QThread.currentThread() != QApplication.instance().thread():
        raise RuntimeError("Frontend callback ran outside Maya's UI thread")


class SceneAPI:
    def selection(self):
        from maya import cmds

        assert_ui_thread()
        return cmds.ls(selection=True, long=True) or []


class Session:
    """Own only the acceptance dock; leave all scene objects and user panels alone."""

    def __init__(self, frontend=None, adapter=None):
        if adapter is None:
            import auroraview_maya as adapter

        self.adapter = adapter
        self.frontend = Path(frontend or Path(__file__).parents[1] / "examples" / "frontend")
        self.name = "AuroraViewFrontendAcceptance"
        self.before = scene_state()
        self.reports = []
        self.closed = 0
        self.generation = 0
        self.dock = None
        self.reopen()

    def _on_close(self):
        self.closed += 1

    def _summarize(self, count):
        assert_ui_thread()
        return "{} objects selected".format(count)

    def _roundtrip(self, token):
        assert_ui_thread()
        self.dock.widget.emit("probe.event", {"token": token})
        return {"sent": token}

    def _report(self, payload):
        assert_ui_thread()
        self.reports.append(payload)

    def reopen(self):
        assert_ui_thread()
        if self.dock is not None:
            self.dock.close()
        self.generation += 1
        self.reports = []
        self.dock = self.adapter.dock_webview(
            self.name,
            "AuroraView frontend acceptance",
            frontend=self.frontend,
            area="floating",
            initial_width=420,
            api=SceneAPI(),
            bindings={
                "tools.summarize": self._summarize,
                "probe.roundtrip": self._roundtrip,
                "probe.report": self._report,
            },
            on_close=self._on_close,
        )
        return self.status()

    def probe(self):
        """Dispatch an asynchronous JS/RPC/event check; read status() afterward."""
        self.dock.widget.eval_js(
            """
(async function () {
  const av = window.auroraview;
  if (document.body.dataset.ready !== 'true') throw Error('Frontend not ready');
  if (getComputedStyle(document.body).getPropertyValue('--frontend-assets').trim() !== 'loaded') {
    throw Error('Relative stylesheet missing');
  }
  const selection = await av.call('api.selection');
  const summary = await av.call('tools.summarize', {count: selection.length});
  const token = 'maya-frontend-roundtrip';
  let off;
  const event = new Promise((resolve, reject) => {
    const timer = setTimeout(() => { off(); reject(Error('Host event timeout')); }, 5000);
    off = av.on('probe.event', value => {clearTimeout(timer); off(); resolve(value);});
  });
  const sent = await av.call('probe.roundtrip', {token});
  const received = await event;
  if (sent.sent !== token || received.token !== token) throw Error('Event mismatch');
  await av.call('probe.report', {payload: {
    ok: true, selection, summary, url: location.href,
    title: document.title, event: received.token
  }});
})().catch(error => window.auroraview.call('probe.report', {
  payload: {ok: false, error: String(error.stack || error)}
}));
"""
        )
        return {"dispatched": self.generation}

    def status(self):
        return {
            "generation": self.generation,
            "closed": self.closed,
            "reports": list(self.reports),
            "scene_unchanged": scene_state() == self.before,
        }

    def close(self):
        from maya import cmds

        assert_ui_thread()
        self.dock.close()
        result = self.status()
        result["control_removed"] = not cmds.workspaceControl(self.name, query=True, exists=True)
        result["registry_removed"] = self.adapter.get_dock(self.name) is None
        return result
