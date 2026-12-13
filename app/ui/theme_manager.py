from __future__ import annotations

import re

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QGuiApplication

from app.services.theme_preference_service import ThemePreferenceService
from app.system.resources import resource_path


class ThemeManager(QObject):
    """Applies and persists the global SmartFile component theme."""

    changed = pyqtSignal(str, str)
    ACCENTS = {"blue": "#2563eb", "green": "#159447", "violet": "#7c3aed"}

    def __init__(self, application, database):
        super().__init__(application)
        self.application = application
        self.preferences = ThemePreferenceService(database)
        self.user_id = None
        self.theme = "system"
        self.accent = "blue"
        self.base_stylesheet = resource_path("assets/style.qss").read_text(encoding="utf-8")
        self.apply()

    def load_for_user(self, user_id: int) -> dict[str, str]:
        self.user_id = int(user_id)
        choice = self.preferences.get(self.user_id)
        self.theme, self.accent = choice["theme"], choice["accent_color"]
        self.apply()
        return choice

    def set_preferences(self, theme: str, accent: str) -> dict[str, str]:
        if self.user_id is None:
            raise RuntimeError("Entre na conta para salvar as preferências de aparência.")
        choice = self.preferences.save(self.user_id, theme, accent)
        self.theme, self.accent = choice["theme"], choice["accent_color"]
        self.apply()
        return choice

    def effective_theme(self) -> str:
        if self.theme != "system":
            return self.theme
        scheme = QGuiApplication.styleHints().colorScheme()
        return "light" if scheme.name == "Light" else "dark"

    @staticmethod
    def _rgb(value: str):
        value = value.lstrip("#")
        return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))

    @classmethod
    def _luminance(cls, value: str) -> float:
        red, green, blue = cls._rgb(value)
        return (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255

    @classmethod
    def _neutral(cls, value: str) -> bool:
        red, green, blue = cls._rgb(value)
        return max(red, green, blue) - min(red, green, blue) < 26

    @classmethod
    def _color_for(cls, value: str, prop: str, selector: str, mode: str) -> str:
        value = value.lower()
        if not re.fullmatch(r"#[0-9a-f]{6}", value):
            return value
        lum, neutral = cls._luminance(value), cls._neutral(value)
        primary = any(token in selector.lower() for token in ("primary", "capturepdfged", "documentsave", "documentcodeinterpret", "selected", "checked"))
        if prop.startswith("border") or prop == "outline":
            if neutral:
                return "#354354" if mode == "dark" else "#cbd5e1"
            return value
        if prop in {"color", "selection-color"}:
            if primary and lum < 0.72:
                return "#ffffff"
            if neutral and lum > 0.82:
                return "#e5e7eb" if mode == "dark" else "#172033"
            if neutral and lum < 0.32:
                return "#172033" if mode == "light" else "#e5e7eb"
            return value
        if prop in {"background", "background-color", "alternate-background-color", "selection-background-color"}:
            if prop == "selection-background-color":
                return "#244a79" if mode == "dark" else "#dbeafe"
            if neutral:
                if mode == "light":
                    if lum < 0.24: return "#f5f7fa"
                    if lum < 0.58: return "#e9eef4"
                else:
                    if lum > 0.94: return "#171c22"
                    if lum > 0.78: return "#20262d"
            return value
        return value

    @classmethod
    def _transform(cls, stylesheet: str, mode: str) -> str:
        block = re.compile(r"([^{}]+)\{([^{}]*)\}")

        def replace_block(match):
            selector, body = match.group(1), match.group(2)
            declarations = []
            for declaration in body.split(";"):
                if ":" not in declaration:
                    declarations.append(declaration)
                    continue
                prop, value = declaration.split(":", 1)
                prop = prop.strip()
                value = re.sub(
                    r"#[0-9a-fA-F]{6}",
                    lambda color: cls._color_for(color.group(), prop, selector, mode),
                    value,
                )
                declarations.append(f"{prop}: {value.strip()}")
            return f"{selector}{{{'; '.join(declarations)}}}"

        return block.sub(replace_block, stylesheet)

    def apply(self) -> None:
        mode = self.effective_theme()
        stylesheet = self._transform(self.base_stylesheet, mode)
        accent = self.ACCENTS[self.accent]
        stylesheet += f"""
            /* Global interactive states: consistent across all modules. */
            QTabBar::tab:selected {{ border-bottom: 2px solid {accent}; }}
            QAbstractItemView::item:selected {{ background: {accent}; color: #ffffff; }}
            QPushButton:checked, QToolButton:checked {{ border-color: {accent}; }}
            QPushButton#appearancePreviewAction {{ background: {accent}; color: #ffffff; border: none; padding: 8px 14px; }}
            QWidget#documentsView QPushButton#documentToolbarButton:checked {{ background: {accent}; color: #ffffff; }}
            QDialog[themeSurface="dialog"] {{ background: {'#171c22' if mode == 'dark' else '#f7f9fb'}; color: {'#e5e7eb' if mode == 'dark' else '#172033'}; }}
            QDialog[themeSurface="dialog"] QLabel {{ background: transparent; color: {'#e5e7eb' if mode == 'dark' else '#172033'}; }}
            QDialog[themeSurface="dialog"] QLineEdit, QDialog[themeSurface="dialog"] QTextEdit,
            QDialog[themeSurface="dialog"] QComboBox, QDialog[themeSurface="dialog"] QTableWidget,
            QDialog[themeSurface="dialog"] QTreeWidget {{ background: {'#20262d' if mode == 'dark' else '#ffffff'}; color: {'#e5e7eb' if mode == 'dark' else '#172033'}; border-color: {'#46515d' if mode == 'dark' else '#cbd5e1'}; }}
        """
        self.application.setStyleSheet(stylesheet)
        self.application.setProperty("smartfileTheme", mode)
        self.application.setProperty("smartfileAccent", accent)
        self.changed.emit(self.theme, self.accent)
