import traceback
import typing

from PyQt5.QtCore import Qt, QPointF, QTimer, QRectF, QPoint, QRect
from PyQt5.QtGui import *
from PyQt5.QtWidgets import *

from . import log, ICON_VISIBLE, ICON_NOVISIBLE, ICON_REFRESH, ICON_CANCEL, ICON_OK
from .filter import Filter

COLOR_ACTIVE = (0, 120, 215)
COLOR_CHECKER = (45, 45, 45)
COLOR_VIEW_BG = (30, 30, 30)
COLOR_VIEW_TEXT = (160, 160, 160)

class FilterWindow(QDialog):
    def __init__(self, data, width, height, parent=None):
        super().__init__(parent)

        # filter bs
        self.filter = Filter(data, width, height)

        # configure
        self.setWindowTitle("Anisotropic Kuwahara")
        self.resize(800, 600)

        # layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0) # flush edges

        splitter = QSplitter(Qt.Horizontal, self)

        ## view
        self.viewer = ImageView(self)
        splitter.addWidget(self.viewer)
        image = QImage(data, width, height, width * 4, QImage.Format_RGBA8888)
        self.viewer.set_pixmap(QPixmap.fromImage(image))

        ## options
        self.options = Options(self, filter=self.filter)
        splitter.addWidget(self.options)

        layout_options = self.options.layout()

        btn_refresh = QPushButton("Refresh")
        btn_refresh.setIcon(ICON_REFRESH)
        btn_refresh.clicked.connect(self.update_render)
        layout_options.addWidget(btn_refresh)

        self.check_refresh = QCheckBox("Auto Refresh")
        self.check_refresh.clicked.connect(self._auto_refresh_handler)
        layout_options.addWidget(self.check_refresh)

        ### events
        self.options.props_changed = lambda _: self._auto_refresh_handler()
        self.viewer.selection_changed = lambda _: self._auto_refresh_handler()

        ## footer
        layout_options.addStretch()
        
        btn_apply = QPushButton("Add Layer")
        btn_apply.setIcon(ICON_OK)
        btn_apply.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.setIcon(ICON_CANCEL)
        btn_cancel.clicked.connect(self.reject)
        layout_buttons = QHBoxLayout()
        layout_buttons.addWidget(btn_apply)
        layout_buttons.addWidget(btn_cancel)
        layout_options.addLayout(layout_buttons)

        ## stretching
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setCollapsible(0, False);
        splitter.setCollapsible(1, False);

        layout.addWidget(splitter)

    def _auto_refresh_handler(self):
        if self.check_refresh.isChecked():
            self.update_render()

    def show_error(self, e):
        log("".join(traceback.format_exception(e)))
        
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Critical)
        msg_box.setWindowTitle("Error — Anisotropic Kuwahara")
        msg_box.setText("Filter has encountered an unexpected error.")
        msg_box.setDetailedText(str(e))
        msg_box.exec_()

    def update_render(self, x = None, y = None, w = None, h = None):
        if any(i is None for i in (x, y, w, h)):
            x = self.viewer.selection.x() if self.viewer.selection else 0
            y = self.viewer.selection.y() if self.viewer.selection else 0
            w = self.viewer.selection.width() if self.viewer.selection else self.viewer.pixmap.width()
            h = self.viewer.selection.height() if self.viewer.selection else self.viewer.pixmap.height()
        
        try:
            data = self.filter.update(x, y, w, h)
        except Exception as e:
            self.show_error(e)
            return

        # update view
        image = QImage(data, w, h, w * 4, QImage.Format_RGBA8888)
        self.viewer.set_view_pixmap(QPixmap.fromImage(image))

    def accept(self):
        print("TODO: fill return value")
        return super().accept()

class Options(QWidget):
    def __init__(self, parent=None, filter: Filter = None):
        super().__init__(parent)

        self.props_changed = None
        self.filter = filter
        self.sliders = []

        layout = QVBoxLayout(self)

        self.setLayout(layout)
        
        self.build_options(layout)
        self.set_defaults()

    def build_options(self, layout):

        layout.addWidget(QLabel("<b>Kuwahara</b>"))
        self.slider_kuwa_radius_flt =\
            self.create_slider(layout, "Radius", (50, 2400))
        self.slider_kuwa_alpha_flt =\
            self.create_slider(layout, "Alpha", (10, 200))
        self.slider_kuwa_spill_flt =\
            self.create_slider(layout, "Hardness", (1, 1600))
        self.slider_kuwa_n_sectors =\
            self.create_slider(layout, "Sectors", (2, 16))

        layout.addWidget(QLabel("Pass"))
        self.combo_kuwa_pass = QComboBox()
        self.combo_kuwa_pass.addItems(["Output", "Structure", "Blur", "Orientation"])
        self.combo_kuwa_pass.currentTextChanged.connect(self.update_props)
        layout.addWidget(self.combo_kuwa_pass)

        button_defaults = QPushButton("Defaults")
        button_defaults.clicked.connect(self.set_defaults)
        layout.addWidget(button_defaults)

        check_realtime = QCheckBox("Realtime")
        def refresh_sliders():
            for s in self.sliders:
                s.setTracking(check_realtime.isChecked())
        check_realtime.clicked.connect(refresh_sliders)
        layout.addWidget(check_realtime)



        layout_header_sal = QHBoxLayout(self)
        layout_header_sal.addWidget(QLabel("<b>Saliency</b>"))
        layout_header_sal.addStretch()
        self.btn_sal_visible = QPushButton()
        def toggle_sal_visible(checked):
            if checked:
                self.btn_sal_visible.setIcon(ICON_VISIBLE)
            else:
                self.btn_sal_visible.setIcon(ICON_NOVISIBLE)
            self.update_props()
        self.btn_sal_visible.setIcon(ICON_NOVISIBLE)
        self.btn_sal_visible.setFlat(True);
        self.btn_sal_visible.setCheckable(True)
        self.btn_sal_visible.setChecked(False)
        self.btn_sal_visible.clicked.connect(toggle_sal_visible)
        layout_header_sal.addWidget(self.btn_sal_visible)
        #layout.addLayout(layout_header_sal)

        #layout.addWidget(QLabel("Method"))
        self.combo_sal_method = QComboBox()
        self.combo_sal_method.addItems([None, "GMBR", "FT"])
        self.combo_sal_method.currentTextChanged.connect(self.update_props)
        #layout.addWidget(self.combo_sal_method)

        self.box_sal = QGroupBox()
        layout_box = QVBoxLayout()

        self.slider_sal_propagation_fac =\
            self.create_slider(layout_box, "Propagation", (1, 1000))
        self.slider_sal_segments =\
            self.create_slider(layout_box, "Segments", (1, 800))
        self.slider_sal_compactness =\
            self.create_slider(layout_box, "Compactness", (1, 20))
        self.slider_sal_color_influence_fac =\
            self.create_slider(layout_box, "Color Influence", (1, 500))

        self.box_sal.setLayout(layout_box)
        #layout.addWidget(self.box_sal)

    def create_slider(self, layout, name, range):
        assert len(range) == 2
        layout.addWidget(QLabel(name))
        slider = QSlider(Qt.Horizontal)
        slider.setTracking(False)
        slider.setRange(range[0], range[1])
        slider.valueChanged.connect(self.update_props)
        layout.addWidget(slider)
        self.sliders.append(slider)
        return slider

    def set_defaults(self):
        self.combo_sal_method.setCurrentText("GMBR")
        self.slider_sal_propagation_fac.setValue(990)
        self.slider_sal_segments.setValue(200)
        self.slider_sal_compactness.setValue(10)
        self.slider_sal_color_influence_fac.setValue(100)

        self.combo_kuwa_pass.setCurrentText("Output")
        self.slider_kuwa_radius_flt.setValue(600)
        self.slider_kuwa_alpha_flt.setValue(100)
        self.slider_kuwa_spill_flt.setValue(800)
        self.slider_kuwa_n_sectors.setValue(8)

    def update_props(self):
        self.box_sal.setDisabled(self.combo_sal_method.currentText() != "GMBR")

        self.filter.show_sal = self.btn_sal_visible.isChecked()

        self.filter.sal_method = self.combo_sal_method.currentText()
        self.filter.sal_propagation = self.slider_sal_propagation_fac.value() / 1000
        self.filter.sal_segments = self.slider_sal_segments.value()
        self.filter.sal_compactness = self.slider_sal_compactness.value()
        self.filter.sal_color_influence = self.slider_sal_color_influence_fac.value() / 1000

        kuwa_pass = self.combo_kuwa_pass.currentText().lower()
        self.filter.kuwa_early = None if kuwa_pass == "output" else kuwa_pass
        self.filter.kuwa_radius = self.slider_kuwa_radius_flt.value() / 100
        self.filter.kuwa_alpha = self.slider_kuwa_alpha_flt.value() / 100
        self.filter.kuwa_q = self.slider_kuwa_spill_flt.value() / 100
        self.filter.kuwa_n_sectors = self.slider_kuwa_n_sectors.value()

        if callable(self.props_changed):
            self.props_changed(self)
        pass

class ImageView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        # configure
        self.setMinimumSize(600, 400)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMouseTracking(True)
        
        # transform
        self.scale = 1.0
        self.offset = QPointF(0.0, 0.0)
        
        # state
        self.pixmap: QPixmap = None
        self.view_pixmap: QPixmap = None

        self.dragging = False
        self.last_mouse_pos = None

        self.selection = None
        self.selecting = False
        self.selection_start = None

        self.selection_changed = None

        # options
        self.min_scale = 1 / 8
        self.max_scale = 16

        tile_size = 16
        self._checker = QPixmap(tile_size * 2, tile_size * 2)
        self._checker.fill(QColor(0, 0, 0, 0))
        p = QPainter(self._checker)
        p.fillRect(tile_size, 0, tile_size, tile_size, QColor(*COLOR_CHECKER, 128))
        p.fillRect(0, tile_size, tile_size, tile_size, QColor(*COLOR_CHECKER, 128))
        p.end()

        QTimer.singleShot(0, self.fit_to_view)

    def set_zoom(self, factor):
        """Sets the zoom factor directly, keeping the center view fixed."""
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        self.zoom_to_point(factor / self.scale, center)

    def zoom_in(self):
        self.set_zoom(self.scale * 1.25)

    def zoom_out(self):
        self.set_zoom(self.scale / 1.25)

    def reset_view(self):
        self.scale = 1.0
        self.offset = QPointF(0.0, 0.0)
        self.update()

    def zoom_to_point(self, factor_multiplier, target_pos):
        """Zooms relative to a specific target position (e.g., mouse cursor)."""
        new_scale = max(self.min_scale, min(self.max_scale, self.scale * factor_multiplier))
        actual_multiplier = new_scale / self.scale
        if actual_multiplier == 1.0:
            return

        # Adjust offset so target_pos remains fixed under the transform
        self.offset = target_pos - (target_pos - self.offset) * actual_multiplier
        self.scale = new_scale
        self.update()

#region Mouse
    def wheelEvent(self, event: QWheelEvent):
        angle = event.angleDelta().y()
        if angle == 0:
            return
        
        factor = 1.15 if angle > 0 else (1.0 / 1.15)
        mouse_pos = QPointF(event.pos())
        self.zoom_to_point(factor, mouse_pos)
        event.accept()

    def mousePressEvent(self, event: QMouseEvent):
        if not self.can_interact():
            return
        
        if (event.modifiers() & Qt.ControlModifier) and event.button() == Qt.LeftButton:
            self.selecting = True
            self.selection_start = (event.localPos() - self.offset) / self.scale
            self.selection = None
            self.view_pixmap = None
            self.update()
            event.accept()
            return
        
        if event.button() in (Qt.LeftButton, Qt.MiddleButton):
            self.dragging = True
            self.last_mouse_pos = event.localPos()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent):
        if not self.can_interact():
            return

        if self.selecting:
            current_pos = (event.localPos() - self.offset) / self.scale
            self.selection = QRectF(self.selection_start, current_pos).normalized().toRect()
            self.selection = self.selection.intersected(self.pixmap.rect())
            self.update()
            event.accept()
            return

        if self.dragging:
            current_pos = event.localPos()
            delta = current_pos - self.last_mouse_pos
            self.offset += delta
            self.last_mouse_pos = current_pos
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if not self.can_interact():
            return

        if self.selecting and event.button() == Qt.LeftButton:
            self.selecting = False
            if callable(self.selection_changed):
                self.selection_changed(self)
            event.accept()
            return
        
        if event.button() in (Qt.LeftButton, Qt.MiddleButton):
            self.dragging = False
            event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.LeftButton:
            self.selection = None
            self.view_pixmap = None
            if callable(self.selection_changed):
                self.selection_changed(self)
            self.update()
            event.accept()
#endregion

    def keyPressEvent(self, event: QKeyEvent):
        if not self.can_interact():
            return

        pan_step = 30
        key = event.key()

        match key:
            case Qt.Key_Left:
                self.offset += QPointF(pan_step, 0)
            case Qt.Key_Right:
                self.offset -= QPointF(pan_step, 0)
            case Qt.Key_Up:
                self.offset += QPointF(0, pan_step)
            case Qt.Key_Down:
                self.offset -= QPointF(0, pan_step)
            case Qt.Key_Plus | Qt.Key_Equal:
                self.zoom_in()
            case Qt.Key_Minus | Qt.Key_Underscore:
                self.zoom_out()
            case Qt.Key_0:
                self.reset_view()
            case Qt.Key_Period:
                self.fit_to_view(self.selection)
            case Qt.Key_F | Qt.Key_Home:
                self.fit_to_view()
            case _:
                super().keyPressEvent(event)
                return

        self.update()
        event.accept()

    def paintEvent(self, event):
        # redraw
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        painter.fillRect(self.rect(), QColor(*COLOR_VIEW_BG))

        if not self.can_interact():
            painter.setPen(QColor(*COLOR_VIEW_TEXT))
            painter.drawText(self.rect(), Qt.AlignCenter, "No image")
            return

        painter.translate(self.offset)
        painter.scale(self.scale, self.scale)

        if self.selection is not None: # draw ghost
            painter.setOpacity(0.5)
        
        painter.drawPixmap(0, 0, self.pixmap)

        painter.setOpacity(1)

        # selection
        if self.selection is not None:
            pen = QPen(QColor(*COLOR_ACTIVE), 2)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawRect(self.selection)
            # actually draw
            painter.drawPixmap(self.selection, self.pixmap, self.selection)

        if self.view_pixmap is None or self.view_pixmap.isNull(): # draw dummy
            r = self.selection if self.selection is not None else self.pixmap.rect()
            painter.drawTiledPixmap(r, self._checker, r.topLeft())
        else: # draw selection
            painter.drawPixmap(self.selection or QPoint(0, 0), self.view_pixmap)

        painter.resetTransform()
        if self.hasFocus():
            pen = QPen(QColor(*COLOR_ACTIVE, 128), 2)
            painter.setPen(pen)
            painter.drawRect(self.rect())

    def resizeEvent(self, event):
        if event.oldSize().isValid() and self.can_interact():
            delta = event.size() - event.oldSize()
            self.offset += QPointF(delta.width() / 2.0, delta.height() / 2.0)
        super().resizeEvent(event)

    def set_view_pixmap(self, pixmap):
        self.view_pixmap = pixmap
        
        if pixmap is None:
            self.selection = None
            if callable(self.selection_changed):
                self.selection_changed(self)

        self.update()

    def set_pixmap(self, pixmap):
        self.pixmap = pixmap

        self.fit_to_view()
        self.update()

    def fit_to_view(self, rect=None):
        if self.pixmap is None or self.pixmap.isNull():
            return

        target = rect if rect is not None else self.pixmap.rect()
        if target.width() <= 0 or target.height() <= 0:
            return

        view_width = self.width()
        view_height = self.height()

        scale_x = view_width / target.width()
        scale_y = view_height / target.height()

        # set scale
        self.scale = min(scale_x, scale_y)

        scaled_w = target.width() * self.scale
        scaled_h = target.height() * self.scale

        # center
        offset_x = (view_width - scaled_w) / 2.0 - target.x() * self.scale
        offset_y = (view_height - scaled_h) / 2.0 - target.y() * self.scale
        self.offset = QPointF(offset_x, offset_y)

    def can_interact(self):
        return self.pixmap and not self.pixmap.isNull()