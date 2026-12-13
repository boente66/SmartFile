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
    TOKENS = {
        "light": {
            "window": "#f4f7fb", "surface": "#ffffff", "surface_alt": "#edf2f8",
            "input": "#ffffff", "text": "#172033", "muted": "#5d6b7e",
            "border": "#cbd5e1", "hover": "#eaf1f9", "selection": "#dbeafe",
            "selection_text": "#173b6d",
        },
        "dark": {
            "window": "#131a22", "surface": "#1b2430", "surface_alt": "#222d3a",
            "input": "#18212b", "text": "#e7edf5", "muted": "#a8b4c3",
            "border": "#3a4757", "hover": "#29384b", "selection": "#334c6a",
            "selection_text": "#ffffff",
        },
    }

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

    @classmethod
    def tokens_for(cls, theme: str, accent: str = "blue") -> dict[str, str]:
        """Return resolved semantic colors for a theme and accent choice."""
        if theme == "system":
            scheme = QGuiApplication.styleHints().colorScheme()
            theme = "light" if scheme.name == "Light" else "dark"
        if theme not in cls.TOKENS or accent not in cls.ACCENTS:
            raise ValueError("Tema ou cor de destaque inválida.")
        return {**cls.TOKENS[theme], "accent": cls.ACCENTS[accent]}

    @staticmethod
    def _semantic_stylesheet(tokens: dict[str, str]) -> str:
        """Style shared Qt primitives from semantic tokens, independent of screens."""
        t = tokens
        return f"""
            /* Semantic surface roles used by new and migrated components. */
            QWidget[themeRole="window"], QMainWindow, QDialog {{ background: {t['window']}; color: {t['text']}; }}
            QWidget[themeRole="surface"], QFrame[themeRole="surface"] {{ background: {t['surface']}; color: {t['text']}; }}
            QWidget[themeRole="surfaceAlt"], QFrame[themeRole="surfaceAlt"] {{ background: {t['surface_alt']}; color: {t['text']}; }}
            QLabel[themeRole="muted"] {{ color: {t['muted']}; }}
            QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox,
            QDateEdit, QTimeEdit, QDateTimeEdit {{
                background: {t['input']}; color: {t['text']}; border: 1px solid {t['border']};
                selection-background-color: {t['accent']}; selection-color: #ffffff;
            }}
            QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
            QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {{ border: 1px solid {t['accent']}; }}
            QPushButton, QToolButton {{ background: {t['surface']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 6px; padding: 6px 10px; }}
            QPushButton:hover, QToolButton:hover {{ background: {t['hover']}; }}
            QPushButton:checked, QToolButton:checked {{ background: {t['selection']};
                color: {t['text']}; border-color: {t['accent']}; }}
            QPushButton:disabled, QToolButton:disabled {{ color: {t['muted']}; }}
            QTableView, QTableWidget, QTreeView, QTreeWidget, QListView, QListWidget {{
                background: {t['surface']}; alternate-background-color: {t['surface_alt']};
                color: {t['text']}; border: 1px solid {t['border']};
                selection-background-color: {t['accent']}; selection-color: #ffffff;
            }}
            QTabWidget::pane {{ background: {t['surface']}; border: 1px solid {t['border']}; }}
            QTabBar::tab {{ background: {t['surface_alt']}; color: {t['muted']};
                border: 1px solid {t['border']}; padding: 7px 12px; }}
            QTabBar::tab:selected {{ background: {t['surface']}; color: {t['text']};
                border-bottom: 2px solid {t['accent']}; }}
            QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; }}
            QMenu::item:selected {{ background: {t['selection']}; color: {t['text']}; }}
            QToolTip {{ background: {t['surface_alt']}; color: {t['text']}; border: 1px solid {t['border']}; }}
        """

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
        tokens = self.tokens_for(mode, self.accent)
        stylesheet += self._semantic_stylesheet(tokens)
        stylesheet += f"""
            QPushButton#appearancePreviewAction {{ background: {accent}; color: #ffffff; border: none; padding: 8px 14px; }}
            QWidget#documentsView QPushButton#documentToolbarButton:checked {{ background: {accent}; color: #ffffff; }}
            QDialog[themeSurface="dialog"] {{ background: {tokens['window']}; color: {tokens['text']}; }}
            QDialog[themeSurface="dialog"] QLabel {{ background: transparent; color: {tokens['text']}; }}
            QDialog[themeSurface="dialog"] QLineEdit, QDialog[themeSurface="dialog"] QTextEdit,
            QDialog[themeSurface="dialog"] QComboBox, QDialog[themeSurface="dialog"] QTableWidget,
            QDialog[themeSurface="dialog"] QTreeWidget {{ background: {tokens['input']}; color: {tokens['text']}; border-color: {tokens['border']}; }}
        """
        self.application.setStyleSheet(stylesheet)
        self.application.setProperty("smartfileTheme", mode)
        self.application.setProperty("smartfileAccent", accent)
        self.changed.emit(self.theme, self.accent)
