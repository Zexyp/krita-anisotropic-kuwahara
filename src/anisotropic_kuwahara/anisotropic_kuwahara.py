from functools import wraps

import moderngl
import numpy as np
from krita import Extension, Krita
from PyQt5.QtWidgets import QMessageBox, QMenu, QDialog
from PyQt5.QtGui import QOpenGLContext

from . import log

ICON_VISIBLE = Krita.instance().icon("visible")
ICON_NOVISIBLE = Krita.instance().icon("novisible")

def preserve_gl_context(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        prev_ctx = QOpenGLContext.currentContext()
        prev_surface = prev_ctx.surface() if prev_ctx is not None else None
        try:
            return func(*args, **kwargs)
        finally:
            if prev_ctx is not None and prev_surface is not None:
                prev_ctx.makeCurrent(prev_surface)
    return wrapper


class AnisotropicKuwahara(Extension):
    def __init__(self, parent):
        super().__init__(parent)

        self.app = parent
        self.action = None

    def setup(self):
        pass

    def createActions(self, window):
        self.action = window.createAction("anisotropic_kuwahara", "Anisotropic Kuwahara...", "Filter/artistic_filters")
        self.action.triggered.connect(self._apply)

    def _apply(self):
        if (doc := self.app.activeDocument()) is None:
            QMessageBox.warning(None, "Anisotropic Kuwahara", "Filter isn't available at the moment.\n(Krita is such a pain in the ass when you try to just disable a simple menu item)")
            return
        if (node := doc.activeNode()) is None or node.type() != "paintlayer":
            QMessageBox.warning(None, "Anisotropic Kuwahara", "No <b>Paint Layer</b> selected.")
            return

        log("node info\n" +
          f"  name:  {node.name()}\n" +
          f"  model: {node.colorModel()}\n" +
          f"  depth: {node.colorDepth()}")

        assert node.colorDepth() == "U8", "unsupported"
        assert node.colorModel() == "RGBA", "unsupported"

        main_window = self.app.activeWindow().qwindow()

        from .dialog import GLFilterWindow

        w, h = doc.width(), doc.height()
        raw = bytes(node.pixelData(0, 0, w, h))

        dialog = GLFilterWindow(parent=main_window,
                                data=raw,
                                width=w,
                                height=h)
        if dialog.exec_() == QDialog.Accepted:
            print("Filter applied!")
        else:
            print("Filter cancelled.")
        return

        destnode = doc.createNode("Kuwahara", "paintlayer")
        doc.rootNode().addChildNode(destnode, None)
        
        w, h = doc.width(), doc.height()
        
        raw = bytes(node.pixelData(0, 0, w, h))

        destnode.setPixelData(self._run(raw, w, h, node.colorDepth(), node.colorModel()), 0, 0, w, h)

        doc.refreshProjection()
