from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenuBar, QSizePolicy, QToolButton, QWidget

from .. import edition
from ..i18n import tr
from . import theme

HEIGHT = 32
EDGE = 5


class TitleBar(QWidget):
    def __init__(self, parent=None, logo: QPixmap | None = None):
        super().__init__(parent)
        self.setObjectName("titlebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(HEIGHT)
        self.logo = QLabel()
        if logo is not None and not logo.isNull():
            self.logo.setPixmap(logo.scaledToHeight(HEIGHT - 10, Qt.TransformationMode.SmoothTransformation))
        self.logo.setToolTip(edition.NAME)
        self.menubar = QMenuBar()
        self.menubar.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.title = QLabel()
        self.title.setObjectName("tb_title")
        self.b_min = self._button("tb_min", "─", tr("tb.min", "Réduire"), self._minimize)
        self.b_max = self._button("tb_max", "☐", tr("tb.max", "Agrandir / restaurer"), self._toggle_max)
        self.b_close = self._button("tb_close", "✕", tr("tb.close", "Fermer"), self._close)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self.logo)
        lay.addWidget(self.menubar, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addStretch(1)
        lay.addWidget(self.title)
        for b in (self.b_min, self.b_max, self.b_close):
            lay.addWidget(b)

    def _button(self, name: str, text: str, tip: str, slot) -> QToolButton:
        b = QToolButton()
        b.setObjectName(name)
        b.setText(text)
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(slot)
        return b

    def set_title(self, text: str, tip: str = "") -> None:
        self.title.setText(text)
        self.title.setToolTip(tip or text)

    def _minimize(self) -> None:
        self.window().showMinimized()

    def _toggle_max(self) -> None:
        w = self.window()
        w.showNormal() if w.isMaximized() else w.showMaximized()

    def _close(self) -> None:
        self.window().close()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None and handle.startSystemMove():
                e.accept()
                return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._toggle_max()
            e.accept()
            return
        super().mouseDoubleClickEvent(e)


class FramelessEdges:

    def init_frameless(self) -> None:
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setMouseTracking(True)
        self._apply_edge()

    def _apply_edge(self) -> None:
        m = 0 if (self.isMaximized() or self.isFullScreen()) else EDGE
        self.setContentsMargins(m, m, m, m)

    def _edges_at(self, pos: QPoint):
        if self.isMaximized() or self.isFullScreen():
            return None
        r, x, y = self.rect(), pos.x(), pos.y()
        edges = Qt.Edge(0)
        if x <= EDGE:
            edges |= Qt.Edge.LeftEdge
        elif x >= r.width() - EDGE - 1:
            edges |= Qt.Edge.RightEdge
        if y <= EDGE:
            edges |= Qt.Edge.TopEdge
        elif y >= r.height() - EDGE - 1:
            edges |= Qt.Edge.BottomEdge
        return edges if edges != Qt.Edge(0) else None

    _CURSORS = {
        Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor, Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
        Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor, Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor,
    }

    def _cursor_for(self, edges) -> Qt.CursorShape:
        diag = {(Qt.Edge.LeftEdge | Qt.Edge.TopEdge), (Qt.Edge.RightEdge | Qt.Edge.BottomEdge)}
        if edges in diag:
            return Qt.CursorShape.SizeFDiagCursor
        if edges in {(Qt.Edge.RightEdge | Qt.Edge.TopEdge), (Qt.Edge.LeftEdge | Qt.Edge.BottomEdge)}:
            return Qt.CursorShape.SizeBDiagCursor
        return self._CURSORS.get(edges, Qt.CursorShape.ArrowCursor)

    def edge_mouse_move(self, e) -> bool:
        edges = self._edges_at(e.position().toPoint())
        if edges is None:
            self.unsetCursor()
            return False
        self.setCursor(self._cursor_for(edges))
        return True

    def edge_mouse_press(self, e) -> bool:
        if e.button() != Qt.MouseButton.LeftButton:
            return False
        edges = self._edges_at(e.position().toPoint())
        handle = self.windowHandle()
        if edges is None or handle is None:
            return False
        return bool(handle.startSystemResize(edges))

    def edge_state_changed(self, e) -> None:
        if e.type() == QEvent.Type.WindowStateChange:
            self._apply_edge()
            tb = getattr(self, "titlebar", None)
            if tb is not None:
                tb.b_max.setText("❐" if self.isMaximized() else "☐")

    def edge_paint(self) -> None:
        if self.isMaximized() or self.isFullScreen():
            return
        p = QPainter(self)
        p.setPen(QPen(theme.c("border"), 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()
