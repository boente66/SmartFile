from __future__ import annotations

import logging
import re
from pathlib import Path

from PyQt6.QtCore import QByteArray, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QIconEngine, QPainter, QPen, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication, QAbstractButton

from app.system.resources import resource_path

logger = logging.getLogger(__name__)


class _ThemedIconEngine(QIconEngine):
    """Resolve SVG colors when Qt paints the icon, so existing icons follow themes."""

    def __init__(self, manager: "IconManager", name: str, explicit_color: str | None = None):
        super().__init__()
        self.manager = manager
        self.name = name
        self.explicit_color = explicit_color

    def clone(self):
        return _ThemedIconEngine(self.manager, self.name, self.explicit_color)

    def paint(self, painter: QPainter, rect, mode, state):
        pixmap = self.pixmap(QSize(max(1, rect.width()), max(1, rect.height())), mode, state)
        painter.drawPixmap(rect, pixmap)

    def pixmap(self, size: QSize, mode, state) -> QPixmap:
        color = self.explicit_color
        if color is None and mode == QIcon.Mode.Disabled:
            color = self.manager.color_for("icon_muted")
        return self.manager.render(self.name, size, color)


class IconManager:
    """Central, theme-aware SVG icon loading with a visible fallback."""

    DEFAULT_SIZE = QSize(18, 18)
    # These are the monochrome neutrals used by the shipped icon set. Accent colors
    # (folder yellow, destructive red, cloud blue, etc.) remain untouched.
    NEUTRAL_COLORS = (
        "#cbd5e1", "#e5e7eb", "#334155", "#526174", "#172033", "#1f2937",
    )
    _missing_reported: set[str] = set()
    _shared: "IconManager | None" = None

    def __init__(self, application=None):
        self.application = application or QApplication.instance()
        self.theme_manager = None
        self._icons_dir = resource_path("assets/icons")
        self._tracked_widgets = []

    @classmethod
    def shared(cls) -> "IconManager":
        if cls._shared is None:
            cls._shared = cls()
        return cls._shared

    @classmethod
    def configure(cls, theme_manager) -> "IconManager":
        manager = cls.shared()
        manager.application = theme_manager.application
        manager.theme_manager = theme_manager
        return manager

    def icon(self, name: str, color: str | None = None) -> QIcon:
        return QIcon(_ThemedIconEngine(self, name, color))

    def apply(self, widget: QAbstractButton, name: str, size: QSize | None = None,
              color: str | None = None) -> None:
        target = size or self.DEFAULT_SIZE
        widget.setIcon(self.icon(name, color))
        widget.setIconSize(target)
        widget.setProperty("smartfileIconName", name)
        try:
            self._tracked_widgets.append(widget)
        except RuntimeError:
            pass

    def color_for(self, role: str = "icon") -> str:
        if self.theme_manager is not None:
            tokens = self.theme_manager.tokens_for(
                self.theme_manager.effective_theme(), self.theme_manager.accent
            )
        else:
            app = self.application or QApplication.instance()
            mode = app.property("smartfileTheme") if app else "dark"
            mode = mode if mode in {"light", "dark", "smartfile"} else "dark"
            from app.ui.theme_manager import ThemeManager
            tokens = ThemeManager.tokens_for(mode, "blue")
        return tokens.get(role, tokens["text"])

    def _path(self, name: str) -> Path | None:
        path = self._icons_dir / f"{name}.svg"
        if path.is_file():
            return path
        if name not in self._missing_reported:
            logger.warning("Ícone '%s' não encontrado em %s; usando fallback.", name, path)
            self._missing_reported.add(name)
        return None

    def render(self, name: str, size: QSize | None = None,
               explicit_color: str | None = None) -> QPixmap:
        target = size or self.DEFAULT_SIZE
        target = QSize(max(1, target.width()), max(1, target.height()))
        path = self._path(name)
        if path is None:
            return self._fallback(target, explicit_color or self.color_for())
        try:
            svg = path.read_text(encoding="utf-8")
            color = explicit_color or self.color_for()
            svg = svg.replace("currentColor", color)
            for neutral in self.NEUTRAL_COLORS:
                svg = re.sub(re.escape(neutral), color, svg, flags=re.IGNORECASE)
            renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
            if not renderer.isValid():
                raise ValueError("SVG inválido")
            pixmap = QPixmap(target)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            return pixmap
        except Exception:
            logger.exception("Falha ao renderizar ícone '%s'; usando fallback.", name)
            return self._fallback(target, explicit_color or self.color_for())

    @staticmethod
    def _fallback(size: QSize, color: str) -> QPixmap:
        pixmap = QPixmap(size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color))
        pen.setWidthF(max(1.2, size.width() / 12))
        painter.setPen(pen)
        margin = max(2, min(size.width(), size.height()) // 8)
        w, h = size.width(), size.height()
        painter.drawRoundedRect(margin, margin, w - 2 * margin, h - 2 * margin, 2, 2)
        painter.drawLine(w // 2, margin + 2, w // 2, h - margin - 2)
        painter.drawLine(margin + 2, h // 2, w - margin - 2, h // 2)
        painter.end()
        return pixmap

    def refresh(self) -> None:
        # QIconEngine re-reads tokens on paint. Force repaint now so all open windows
        # (including tree items, menus and actions) display the new palette immediately.
        app = self.application or QApplication.instance()
        if app is None:
            return
        for top in app.topLevelWidgets():
            top.update()
            for child in top.findChildren(QAbstractButton):
                child.update()
        self._tracked_widgets = [widget for widget in self._tracked_widgets if widget]
