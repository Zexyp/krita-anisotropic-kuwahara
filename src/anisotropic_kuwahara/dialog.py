import traceback
import typing

from PyQt5.QtCore import Qt, QPointF, QTimer, QRectF, QPoint, QRect
from PyQt5.QtGui import *
from PyQt5.QtWidgets import *

from . import log, ICON_VISIBLE, ICON_NOVISIBLE
from .filter import Filter

class GLFilterWindow(QDialog):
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
        image = QImage(data, width, height, width * 4, QImage.Format_RGBA8888).rgbSwapped()
        self.viewer.set_pixmap(QPixmap.fromImage(image))

        ## options
        self.sidebar = Sidebar(self, filter=self.filter)
        splitter.addWidget(self.sidebar)

        layout_sidebar = self.sidebar.layout()

        btn_refresh = QPushButton("Refresh")
        btn_refresh.clicked.connect(self.update_render)
        layout_sidebar.addWidget(btn_refresh)

        check_refresh = QCheckBox("Auto Refresh")
        check_refresh.clicked.connect(lambda: self.update_render() if check_refresh else None)
        def on_selection_changed(sender):
            if check_refresh.isChecked():
                if sender.selection:
                    self.update_render(sender.selection.x(),
                                       sender.selection.y(),
                                       sender.selection.width(),
                                       sender.selection.height())
                else:
                    self.update_render()
        self.viewer.selection_changed = on_selection_changed
        layout_sidebar.addWidget(check_refresh)

        ## footer
        layout_sidebar.addStretch()
        
        btn_apply = QPushButton("Add Layer")
        btn_apply.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        layout_buttons = QHBoxLayout()
        layout_buttons.addWidget(btn_apply)
        layout_buttons.addWidget(btn_cancel)
        layout_sidebar.addLayout(layout_buttons)

        ## stretching
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setCollapsible(0, False);
        splitter.setCollapsible(1, False);

        layout.addWidget(splitter)


    def show_error(self, e):
        log("".join(traceback.format_exception(e)))
        
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Critical)
        msg_box.setWindowTitle("Error")
        msg_box.setText("gl error")
        msg_box.setDetailedText(str(e))
        msg_box.exec_()

        QTimer.singleShot(0, self.reject)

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

class Sidebar(QWidget):
    def __init__(self, parent=None, filter: Filter=None):
        super().__init__(parent)

        self.props_changed = None
        self.filter = filter

        layout = QVBoxLayout(self)

        self.setLayout(layout)
        
        self.build_options(layout)
        self.set_defaults()

    def build_options(self, layout):
        layout_header_sal = QHBoxLayout(self)
        layout_header_sal.addWidget(QLabel("<b>Saliency</b>"))
        self.btn_sal_visible = QPushButton(self)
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
        layout_header_sal.addStretch()
        layout_header_sal.addWidget(self.btn_sal_visible)
        layout.addLayout(layout_header_sal)

        layout.addWidget(QLabel("Method"))
        self.combo_sal_method = QComboBox()
        self.combo_sal_method.addItems(["GMBR", "FT"])
        self.combo_sal_method.currentTextChanged.connect(self.update_props)
        layout.addWidget(self.combo_sal_method)

        self.box_sal = QGroupBox(self)
        layout_box = QVBoxLayout()

        layout_box.addWidget(QLabel("Propagation"))
        self.slider_sal_propagation_fac = QSlider(Qt.Horizontal)
        self.slider_sal_propagation_fac.setRange(1, 1000)
        self.slider_sal_propagation_fac.valueChanged.connect(self.update_props)
        layout_box.addWidget(self.slider_sal_propagation_fac)

        layout_box.addWidget(QLabel("Segments"))
        self.slider_sal_segments = QSlider(Qt.Horizontal)
        self.slider_sal_segments.setRange(10, 400)
        self.slider_sal_segments.valueChanged.connect(self.update_props)
        layout_box.addWidget(self.slider_sal_segments)

        layout_box.addWidget(QLabel("Compactness"))
        self.slider_sal_compactness = QSlider(Qt.Horizontal)
        self.slider_sal_compactness.setRange(1, 20)
        self.slider_sal_compactness.valueChanged.connect(self.update_props)
        layout_box.addWidget(self.slider_sal_compactness)

        layout_box.addWidget(QLabel("Color Influence"))
        self.slider_sal_color_influence_fac = QSlider(Qt.Horizontal)
        self.slider_sal_color_influence_fac.setRange(1, 500)
        self.slider_sal_color_influence_fac.valueChanged.connect(self.update_props)
        layout_box.addWidget(self.slider_sal_color_influence_fac)

        self.box_sal.setLayout(layout_box)
        layout.addWidget(self.box_sal)

        button_defaults = QPushButton("Defaults")
        button_defaults.clicked.connect(self.set_defaults)
        layout.addWidget(button_defaults)

    def set_defaults(self):
        self.combo_sal_method.setCurrentText("GMBR")
        self.slider_sal_propagation_fac.setValue(990)
        self.slider_sal_segments.setValue(200)
        self.slider_sal_compactness.setValue(10)
        self.slider_sal_color_influence_fac.setValue(100)

    def update_props(self):
        self.box_sal.setDisabled(self.combo_sal_method.currentText() != "GMBR")

        self.filter.show_sal = self.btn_sal_visible.isChecked()
        self.filter.sal_method = self.combo_sal_method.currentText()
        self.filter.sal_propagation = self.slider_sal_propagation_fac.value() / 1000
        self.filter.sal_segments = self.slider_sal_segments.value()
        self.filter.sal_compactness = self.slider_sal_compactness.value()
        self.filter.sal_color_influence = self.slider_sal_color_influence_fac.value() / 1000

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
        self.pixmap = None
        self.view_pixmap = None

        self.dragging = False
        self.last_mouse_pos = None

        self.selection = None
        self.selecting = False
        self.selection_start = None

        self.selection_changed = None

        # options
        self.min_scale = 0.1
        self.max_scale = 10.0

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
            case Qt.Key_F | Qt.Key_Period:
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
        
        painter.fillRect(self.rect(), QColor(30, 30, 30))

        if self.pixmap is None or self.pixmap.isNull():
            painter.setPen(QColor(160, 160, 160))
            painter.drawText(self.rect(), Qt.AlignCenter, "No image")
            return

        painter.translate(self.offset)
        painter.scale(self.scale, self.scale)

        if self.selection is not None:
            painter.setOpacity(0.5)
        
        painter.drawPixmap(0, 0, self.pixmap)

        painter.setOpacity(1)
        # selection
        if self.selection is not None:
            pen = QPen(QColor(0, 120, 215), 2)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawRect(self.selection)
            
        if self.view_pixmap is None or self.view_pixmap.isNull():
            painter.setPen(QColor(160, 160, 160))
            painter.drawText(self.selection if self.selection is not None else self.pixmap.rect(), Qt.AlignCenter, "Empty")
            return
        
        painter.drawPixmap(self.selection or QPoint(0, 0), self.view_pixmap)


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

    def fit_to_view(self):
        if self.pixmap is None or self.pixmap.isNull():
            return

        view_width = self.width()
        view_height = self.height()
        img_size = self.pixmap.size()
        
        if img_size.width() == 0 or img_size.height() == 0:
            return

        scale_x = view_width / img_size.width()
        scale_y = view_height / img_size.height()

        # set scale
        self.scale = min(scale_x, scale_y)
        
        scaled_w = img_size.width() * self.scale
        scaled_h = img_size.height() * self.scale

        # center
        offset_x = (view_width - scaled_w) / 2.0
        offset_y = (view_height - scaled_h) / 2.0
        self.offset = QPointF(offset_x, offset_y)

    def can_interact(self):
        return self.pixmap and not self.pixmap.isNull()