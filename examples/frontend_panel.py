"""Run in Maya with this package and AuroraView installed."""

from pathlib import Path

from auroraview_maya import maya_undo_chunk, show_frontend


class SceneAPI:
    def selection(self):
        from maya import cmds

        return cmds.ls(selection=True, long=True) or []

    def rename(self, name):
        from maya import cmds

        selection = self.selection()
        if len(selection) != 1:
            raise ValueError("Select one object to rename.")
        with maya_undo_chunk("FrontendRename"):
            return cmds.rename(selection[0], name)


def show(frontend):
    """Pass a built frontend directory or a local HTML file."""
    return show_frontend(
        "AuroraViewFrontend",
        title="Studio tools",
        frontend=Path(frontend),
        api=SceneAPI(),
    )
