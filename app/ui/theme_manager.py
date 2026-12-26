from __future__ import annotations

import re

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QPalette

from app.services.theme_preference_service import ThemePreferenceService
from app.system.resources import resource_path
from app.ui.design_system.icon_manager import IconManager


class ThemeManager(QObject):
    """Applies and persists the global SmartFile component theme."""

    changed = pyqtSignal(str, str)
    ACCENTS = {"blue": "#2563eb", "green": "#159447", "violet": "#7c3aed"}
    TOKENS = {
        "smartfile": {
            "window": "#0d1724", "surface": "#132337", "surface_alt": "#192b40",
            "input": "#0d1928", "text": "#e8f0fa", "muted": "#a3b6ce",
            "border": "#2b3f57", "hover": "#203650", "selection": "#244a79",
            "selection_text": "#ffffff",
        },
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
        self.icon_manager = IconManager.configure(self)
        # Make the existing UI facade and theme system share the same manager.
        from app.ui.icon_provider import IconProvider
        IconProvider.configure(self.icon_manager)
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
        base = cls.TOKENS[theme]
        light = theme == "light"
        return {
            **base,
            "accent": cls.ACCENTS[accent],
            "syntax_number": "#f0bd72" if theme in {"dark", "smartfile"} else "#8b4800",
            "syntax_literal": "#c3a6ff" if theme in {"dark", "smartfile"} else "#7c3aed",
            "syntax_string": "#9bd6aa" if theme in {"dark", "smartfile"} else "#17632d",
            "syntax_key": "#68d8f3" if theme in {"dark", "smartfile"} else "#15548e",
            "icon": base["text"],
            "icon_muted": base["muted"],
            "button": "#263445" if light else base["surface"],
            "button_hover": "#3b4d63" if light else base["hover"],
            "button_checked": cls.ACCENTS[accent] if light else base["selection"],
            "button_disabled": "#64748b" if light else base["surface"],
            "button_text": "#ffffff" if light else base["text"],
            "button_disabled_text": "#e2e8f0" if light else base["muted"],
        }

    @classmethod
    def _semantic_stylesheet(cls, tokens: dict[str, str]) -> str:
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
            QPushButton, QToolButton {{ background: {t['button']}; color: {t['button_text']};
                border: 1px solid {t['border']}; border-radius: 6px; padding: 6px 10px; }}
            QPushButton:hover, QToolButton:hover {{ background: {t['button_hover']}; }}
            QPushButton:checked, QToolButton:checked {{ background: {t['button_checked']};
                color: #ffffff; border-color: {t['accent']}; }}
            QPushButton:disabled, QToolButton:disabled {{ background: {t['button_disabled']}; color: {t['button_disabled_text']}; }}
            /* The login composition stays brand-dark on the left and adapts its
               card, fields and typography colors to the active global theme. */
            QWidget#authBrandPanel {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1,
                stop:0 #071827, stop:0.7 #0b2930, stop:1 #075b36); }}
            QWidget#authBrandPanel QLabel {{ color: #ffffff; }}
            QLabel#authBrandLogo {{ color: #ffffff; font-size: 34px; font-weight: 800; }}
            QLabel#authBrandSubtitle {{ color: #d7e2ea; font-size: 19px; padding-top: 18px; }}
            QLabel#authFeature {{ color: #dce7ed; font-size: 14px; padding: 10px 0; }}
            QWidget#authWindow, QWidget#authFormBackground {{ background: {t['window']}; }}
            QWidget#authCard {{ background: {t['surface']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 14px; }}
            QWidget#authCard QLabel {{ color: {t['text']}; }}
            QLabel#authTitle {{ color: {t['text']}; font-size: 27px; font-weight: 800; }}
            QLabel#authCaption {{ color: {t['muted']}; font-size: 16px; }}
            QWidget#authCard QLineEdit {{ background: {t['input']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 7px; min-height: 42px; padding: 5px 12px; }}
            QWidget#authCard QLineEdit:focus {{ border: 2px solid {t['accent']}; }}
            QPushButton#authPrimary {{ background: {t['accent']}; color: #ffffff; border: none;
                min-height: 44px; font-size: 16px; font-weight: 700; }}
            QPushButton#authPrimary:hover {{ background: {t['accent']}; }}
            QPushButton#authLinkButton {{ background: transparent; border: none; color: {t['accent']};
                padding: 4px 2px; font-weight: 600; }}
            QPushButton#authLinkButton:hover {{ color: {t['accent']}; text-decoration: underline; }}
            QLabel#authError {{ color: #dc2626; font-weight: 600; }}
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
            QScrollBar:vertical {{ background: {t['surface_alt']}; width: 12px;
                margin: 2px; border: none; border-radius: 6px; }}
            QScrollBar:horizontal {{ background: {t['surface_alt']}; height: 12px;
                margin: 2px; border: none; border-radius: 6px; }}
            QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
                background: {t['muted']}; border: 1px solid {t['surface_alt']};
                border-radius: 5px; min-height: 30px; min-width: 30px; }}
            QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{
                background: {t['accent']}; }}
            QScrollBar::handle:vertical:pressed, QScrollBar::handle:horizontal:pressed {{
                background: {t['accent']}; border: 2px solid {t['text']}; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
                width: 0; height: 0; border: none; background: transparent; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical,
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
                background: {t['surface_alt']}; }}
            QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; }}
            QMenu::item:selected {{ background: {t['selection']}; color: {t['text']}; }}
            QToolTip {{ background: {t['surface_alt']}; color: {t['text']}; border: 1px solid {t['border']}; }}
            QWidget#deliveryWorkspace {{ background: {t['window']}; color: {t['text']}; }}
            QWidget#deliveryWorkspace QLabel {{ color: {t['text']}; }}
            QLabel#deliveryTitle {{ font-size: 20px; font-weight: 750; }}
            QLabel#deliverySubtitle, QLabel#deliveryStatus {{ color: {t['muted']}; }}
            QWidget#deliveryWorkspace QPushButton#deliveryShortcut {{ min-height: 30px; }}
            QWidget#deliveryWorkspace QPushButton#deliveryPrimary {{
                background: {t['accent']}; color: #ffffff; border-color: {t['accent']};
                font-weight: 650; min-height: 32px;
            }}
            QWidget#deliveryWorkspace QPushButton#deliveryPrimary:hover {{ background: {t['selection']}; }}
            QFrame#requestDetailsPanel, QFrame#requestCreatePanel {{
                background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px;
            }}
            QLabel#requestSectionTitle, QLabel#requestDetailsHeading {{
                font-size: 15px; font-weight: 700; padding: 3px 2px;
            }}
            QWidget#deliveryWorkspace QLineEdit, QWidget#deliveryWorkspace QComboBox,
            QWidget#deliveryWorkspace QTextEdit, QWidget#deliveryWorkspace QDateTimeEdit {{
                background: {t['input']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 5px; padding: 5px 7px;
            }}
            QWidget#deliveryWorkspace QLineEdit::placeholder {{ color: {t['muted']}; }}
            QWidget#deliveryWorkspace QCheckBox {{ color: {t['text']}; }}
            QListWidget#requestInboxList {{ border: 1px solid {t['border']}; border-radius: 7px; padding: 3px; }}
            QWidget#deliveryWorkspace QListWidget#deliverySentList,
            QWidget#deliveryWorkspace QListWidget#deliveryInboxList {{
                background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']};
                border-radius: 7px; padding: 3px;
            }}
            QWidget#deliveryWorkspace QListWidget#deliverySentList::item,
            QWidget#deliveryWorkspace QListWidget#deliveryInboxList::item {{
                background: {t['surface']}; color: {t['text']}; border: 1px solid transparent;
                padding: 4px; min-height: 54px;
            }}
            QWidget#deliveryWorkspace QListWidget#deliverySentList::item:selected,
            QWidget#deliveryWorkspace QListWidget#deliveryInboxList::item:selected {{
                background: {t['selection']}; color: {t['selection_text']}; border: 0px;
            }}
            QFrame#deliveryListRow {{ background: {t['surface']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 7px; }}
            QFrame#deliveryListRow:hover {{ background: {t['hover']}; }}
            QFrame#deliveryListRow[selected="true"] {{ background: {t['selection']};
                border-color: {t['accent']}; }}
            QListWidget#requestInboxList::item:selected {{
                background: {t['selection']}; border: 0px solid transparent; color: {t['text']};
            }}
            QFrame#requestInboxRow {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 7px; }}
            QFrame#requestInboxRow:hover {{ background: {t['hover']}; }}
            QFrame#requestInboxRow[unread="true"] {{ border-left: 3px solid {t['accent']}; }}
            QFrame#requestInboxRow[selected="true"] {{
                background: {t['selection']}; border-color: {t['accent']};
            }}
            QLabel#requestAvatar {{ background: {t['selection']}; color: {t['accent']}; border-radius: 19px; font-weight: 700; }}
            QLabel#requestRowHeading {{ font-weight: 700; }}
            QLabel#requestRowDocument {{ color: {t['muted']}; }}
            QLabel#requestRowDate, QLabel#requestRowStatus, QLabel#requestRowArrow {{ color: {t['muted']}; }}
            QLabel#requestRowStatus[newRequest="true"] {{ color: {t['accent']}; font-weight: 650; }}
            QSplitter#requestDetailsSplitter::handle {{ background: {t['border']}; width: 5px; }}
        """

    @classmethod
    def _documents_stylesheet(cls, theme: str) -> str:
        """Keep the document browser surfaces coherent in both appearance modes."""
        if theme in {"dark", "smartfile"}:
            window, surface, alt = "#1d1d1d", "#202020", "#292929"
            border, text, muted, input = "#363636", "#e6e6e6", "#b7b7b7", "#292929"
            hover, selected = "#343434", "#244a66"
            nav_selected, green = "#145c3d", "#159447"
        else:
            window, surface, alt = "#ffffff", "#ffffff", "#f5f6f8"
            border, text, muted, input = "#d5d9df", "#172033", "#5d6673", "#ffffff"
            hover, selected = "#eef4fa", "#cfe6fa"
            nav_selected, green = "#d5f3e2", "#087f45"
        return f"""
            QWidget#documentsView, QScrollArea#documentsScrollArea,
            QWidget#documentsScrollContent, QWidget#documentsListPanel {{
                background: {window}; color: {text};
            }}
            QWidget#documentsView QLabel {{ color: {text}; }}
            QFrame#documentWorkspaceHeader, QFrame#documentActionBar,
            QFrame#documentFilterBar, QFrame#documentBrowserHeader,
            QFrame#foldersPanel, QWidget#documentsView QFrame#documentDetailsPanel {{
                background: {surface}; color: {text}; border: 1px solid {border};
            }}
            QWidget#documentsView QLineEdit, QWidget#documentsView QComboBox,
            QWidget#documentsView QPushButton#cloudAccountButton {{
                background: {input}; color: {text}; border: 1px solid {border};
            }}
            QWidget#documentsView QPushButton#documentToolbarButton,
            QWidget#documentsView QPushButton#documentAdvancedFilters,
            QWidget#documentsView QFrame#documentDetailsPanel QPushButton {{
                background: {alt}; color: {text}; border: 1px solid {border};
            }}
            QWidget#documentsView QPushButton#documentToolbarButton[primaryAction="true"],
            QWidget#documentsView QFrame#documentDetailsPanel QPushButton#primary {{
                background: {green}; color: #ffffff; border-color: {green};
            }}
            QWidget#documentsView QPushButton#documentToolbarButton:hover,
            QWidget#documentsView QPushButton#documentAdvancedFilters:hover,
            QWidget#documentsView QFrame#documentDetailsPanel QPushButton:hover {{
                background: {hover}; color: {text};
            }}
            QWidget#documentsView QPushButton#documentToolbarButton[primaryAction="true"]:hover,
            QWidget#documentsView QFrame#documentDetailsPanel QPushButton#primary:hover {{
                background: {green}; color: #ffffff;
            }}
            QWidget#documentsView QLabel#documentHeaderCaption,
            QWidget#documentsView QLabel#documentFilterCaption,
            QWidget#documentsView QLabel#documentSelectionStatus,
            QWidget#documentsView QLabel#storageUsageLabel,
            QWidget#documentsView QLabel#cloudStorageQuotaLabel {{ color: {muted}; }}
            QWidget#documentsView QLabel#documentBreadcrumb {{ color: {text}; }}
            QFrame#foldersPanel QTreeWidget, QWidget#documentsView QTableWidget,
            QWidget#documentsView QScrollArea#documentDetailsScroll,
            QWidget#documentsView QWidget#documentDetailsContent,
            QWidget#documentsView QScrollArea#documentDetailsScroll QWidget#qt_scrollarea_viewport {{
                background: {surface}; color: {text}; border-color: {border};
            }}
            QWidget#documentsView QTableWidget {{ alternate-background-color: {alt};
                gridline-color: {border}; selection-background-color: {selected};
                selection-color: {text}; }}
            QWidget#documentsView QHeaderView::section {{ background: {alt};
                color: {muted}; border-color: {border}; }}
            QFrame#foldersPanel QTreeWidget::item:selected,
            QFrame#foldersPanel QPushButton#documentNavigationButton:checked {{
                background: {nav_selected}; color: {text};
            }}
            QFrame#foldersPanel QPushButton#documentNavigationButton {{
                background: transparent; color: {text}; border: none;
            }}
            QWidget#documentsView QLabel#documentSyncStatus {{ color: {green}; }}
            QWidget#documentsView QProgressBar {{ background: {alt}; color: {muted}; }}
            QWidget#documentsView QProgressBar::chunk {{ background: {green}; }}
        """

    @classmethod
    def _capture_pdf_stylesheet(cls, theme: str, accent: str) -> str:
        """Theme the capture workspace without changing its scanner/PDF controls."""
        if theme in {"dark", "smartfile"}:
            window, surface, panel = "#0c1219", "#111923", "#151e29"
            preview, field = "#101820", "#151f2a"
            border, text, muted = "#2b3745", "#e5edf5", "#a9b6c5"
            hover, selected, hint = "#1d2c3b", "#123d6d", "#142a43"
            hint_text = "#b9d9ff"
        else:
            window, surface, panel = "#f4f7fc", "#ffffff", "#ffffff"
            preview, field = "#f7f9fd", "#ffffff"
            border, text, muted = "#d5deea", "#14213a", "#53627a"
            hover, selected, hint = "#eaf2ff", "#d8e9ff", "#eaf2ff"
            hint_text = "#234776"
        return f"""
            QWidget#capturePdf {{ background: {window}; color: {text}; }}
            QWidget#capturePdf QLabel {{ color: {text}; }}
            QWidget#capturePdf QPushButton, QWidget#capturePdf QToolButton {{
                background: {surface}; color: {text}; border: 1px solid {border};
            }}
            QWidget#capturePdf QToolButton#capturePdfToolbarButton {{
                background: transparent; color: {text}; border-color: transparent;
            }}
            QFrame#capturePdfHeader, QFrame#capturePdfFooter {{
                background: {surface}; color: {text}; border-color: {border};
            }}
            QLabel#capturePdfTitle {{ color: {text}; }}
            QLabel#capturePdfSubtitle, QLabel#capturePdfOrigin {{ color: {muted}; }}
            QToolButton#capturePdfToolbarButton {{ background: transparent; color: {text};
                border: 1px solid transparent; }}
            QToolButton#capturePdfToolbarButton:hover,
            QToolButton#capturePdfToolbarButton:checked {{ background: {hover};
                border-color: {accent}; color: {accent}; }}
            QWidget#capturePdf QToolButton#capturePdfToolbarButton:hover,
            QWidget#capturePdf QToolButton#capturePdfToolbarButton:checked {{
                background: {hover}; border-color: {accent}; color: {accent};
            }}
            QScrollArea#capturePdfScanScroll,
            QScrollArea#capturePdfScanScroll QWidget#qt_scrollarea_viewport,
            QFrame#capturePdfPanel {{ background: {panel}; color: {text}; border-color: {border}; }}
            QFrame#capturePdfPreviewPanel {{ background: {preview}; color: {text}; }}
            QSplitter#capturePdfSplitter::handle {{ background: {border}; }}
            QLabel#capturePdfSection {{ color: {text}; }}
            QWidget#capturePdf QComboBox {{ background: {field}; color: {text};
                border: 1px solid {border}; }}
            QWidget#capturePdf QComboBox QAbstractItemView {{ background: {surface};
                color: {text}; selection-background-color: {selected};
                selection-color: {text}; border: 1px solid {border}; }}
            QWidget#capturePdf QCheckBox {{ color: {text}; }}
            QWidget#capturePdf QCheckBox::indicator {{ background: {field};
                border: 1px solid {border}; border-radius: 3px; }}
            QWidget#capturePdf QCheckBox::indicator:checked {{ background: {accent};
                border-color: {accent}; }}
            QLabel#capturePdfHint {{ background: {hint}; color: {hint_text};
                border: 1px solid {border}; }}
            QWidget#capturePdf QPushButton#capturePdfPrimary {{ background: {accent}; color: #ffffff;
                border: none; }}
            QWidget#capturePdf QPushButton#capturePdfPrimary:hover {{ background: {accent}; color: #ffffff; }}
            QWidget#capturePdf QPushButton#capturePdfWideButton {{ background: {surface}; color: {text};
                border: 1px solid {border}; }}
            QWidget#capturePdf QPushButton#capturePdfWideButton:hover {{ background: {hover};
                border-color: {accent}; }}
            QWidget#capturePdf QPushButton#capturePdfAction {{ background: transparent; color: {text};
                border: 1px solid transparent; }}
            QWidget#capturePdf QPushButton#capturePdfAction:hover {{ background: {hover};
                border-color: {border}; }}
            QListWidget#capturePdfPages {{ background: {panel}; color: {text};
                border: none; }}
            QListWidget#capturePdfPages::item {{ background: {surface};
                color: {text}; border: 1px solid transparent; }}
            QListWidget#capturePdfPages::item:selected {{ background: {selected};
                border: 2px solid {accent}; color: {text}; }}
            QWidget#capturePdfPreview QScrollArea {{ background: {preview}; border: none; }}
            QLabel#capturePdfPageIndicator {{ background: {surface}; color: {text};
                border: 1px solid {border}; }}
            QWidget#capturePdf QPushButton#capturePdfGed {{ background: {accent}; color: #ffffff;
                border: none; }}
            QWidget#capturePdf QPushButton#capturePdfGed:hover {{ background: {accent}; color: #ffffff; }}
        """

    @classmethod
    def _studio_stylesheet(cls, theme: str, accent: str) -> str:
        """Style the document-pattern workbench in both reference appearances."""
        if theme == "smartfile":
            window, surface, panel = "#08121e", "#0f1a28", "#111c2b"
            editor, input_bg = "#07121e", "#152234"
            border, text, muted = "#25364a", "#eaf0f8", "#a3b3c8"
            hover, selected, table_alt = "#192b40", "#0d55aa", "#132235"
            success_bg, success_border, success_text = "#063c28", "#12a64f", "#d7f8e5"
            error_bg, error_text = "#421c25", "#ffd6dc"
        elif theme == "dark":
            window, surface, panel = "#131a22", "#1b2430", "#1b2430"
            editor, input_bg = "#121820", "#18212b"
            border, text, muted = "#3a4757", "#e7edf5", "#a8b4c3"
            hover, selected, table_alt = "#29384b", "#334c6a", "#222d3a"
            success_bg, success_border, success_text = "#123c2b", "#22a65b", "#dcfce7"
            error_bg, error_text = "#421c25", "#ffd6dc"
        else:
            window, surface, panel = "#f4f7fc", "#ffffff", "#ffffff"
            editor, input_bg = "#ffffff", "#ffffff"
            border, text, muted = "#d5deea", "#111e36", "#53627a"
            hover, selected, table_alt = "#eaf2ff", "#d8e9ff", "#f1f5fa"
            success_bg, success_border, success_text = "#e9fbed", "#22c55e", "#14532d"
            error_bg, error_text = "#fff0f0", "#9f1239"
        return f"""
            QDialog#documentStudio {{ background: {window}; color: {text}; }}
            QFrame#studioToolbar {{ background: {surface}; color: {text};
                border-bottom: 1px solid {border}; }}
            QDialog#documentStudio QTabWidget::pane {{ background: {surface};
                color: {text}; border: 1px solid {border}; }}
            QTabBar#studioSectionTabs::tab {{ background: {panel}; color: {muted};
                border: 1px solid {border}; border-bottom: 2px solid transparent;
                padding: 9px 14px; min-width: 150px; }}
            QTabBar#studioSectionTabs::tab:selected {{ background: {surface};
                color: {accent}; border-bottom: 2px solid {accent}; font-weight: 700; }}
            QTabBar#studioEditorTabs::tab {{ background: {panel}; color: {muted};
                border: 1px solid {border}; padding: 7px 12px; }}
            QTabBar#studioEditorTabs::tab:selected {{ background: {surface};
                color: {accent}; border-bottom: 2px solid {accent}; }}
            QFrame#studioExplorer, QWidget#studioTestPanel {{ background: {surface};
                color: {text}; border: 1px solid {border}; }}
            QLabel#studioExplorerHeading {{ color: {text}; font-size: 15px;
                font-weight: 700; }}
            QLabel#studioPanelTitle {{ color: {text}; font-size: 14px; font-weight: 700; }}
            QFrame#studioEditorPane {{ background: {editor}; color: {text};
                border-left: 1px solid {border}; border-right: 1px solid {border}; }}
            QLabel#studioEditorFileTab {{ background: {surface}; color: {text};
                border-bottom: 1px solid {border}; padding: 9px 12px; }}
            QTextEdit#studioJsonEditor, QPlainTextEdit#studioJsonEditor {{ background: {editor}; color: {text};
                selection-background-color: {selected}; border: none;
                font-family: Consolas, 'DejaVu Sans Mono', monospace;
                font-size: 13px; padding: 10px; }}
            QLabel#studioEditorStatus {{ background: {surface}; color: {muted};
                border-top: 1px solid {border}; padding: 4px 10px; font-size: 10px; }}
            QFrame#studioFooter {{ background: {surface}; color: {text};
                border-top: 1px solid {border}; }}
            QTreeWidget#studioTree {{ background: {panel}; color: {text};
                border: none; alternate-background-color: {table_alt}; }}
            QTreeWidget#studioTree::item {{ padding: 5px 3px; }}
            QTreeWidget#studioTree::item:selected {{ background: {selected}; color: {text}; }}
            QDialog#documentStudio QLineEdit, QDialog#documentStudio QComboBox,
            QDialog#documentStudio QTextEdit {{ background: {input_bg}; color: {text};
                border: 1px solid {border}; border-radius: 5px; min-height: 29px;
                padding: 2px 8px; selection-background-color: {accent};
                selection-color: #ffffff; }}
            QLineEdit#studioSearch {{ padding: 7px; border-radius: 6px; }}
            QDialog#documentStudio QLineEdit:focus, QDialog#documentStudio QComboBox:focus,
            QDialog#documentStudio QTextEdit:focus {{ border-color: {accent}; }}
            QDialog#documentStudio QTableWidget {{ background: {surface};
                alternate-background-color: {table_alt}; color: {text};
                border: 1px solid {border}; border-radius: 6px; gridline-color: {border};
                selection-background-color: {selected}; selection-color: {text}; }}
            QDialog#documentStudio QHeaderView::section {{ background: {table_alt};
                color: {muted}; border: 1px solid {border}; padding: 5px; }}
            QDialog#documentStudio QPushButton {{ background: {panel}; color: {text};
                border: 1px solid {border}; border-radius: 5px; padding: 5px 9px;
                min-height: 28px; }}
            QDialog#documentStudio QPushButton:hover {{ background: {hover};
                border-color: {accent}; }}
            QDialog#documentStudio QPushButton#studioSaveButton,
            QDialog#documentStudio QPushButton#studioValidateButton {{ background: {surface};
                color: {text}; border: 1px solid {border}; }}
            QDialog#documentStudio QPushButton#studioPublishButton,
            QDialog#documentStudio QPushButton#studioRunTest {{ background: {accent};
                color: #ffffff; border: 1px solid {accent}; font-weight: 650; }}
            QDialog#documentStudio QPushButton#studioNewDraft {{ background: {panel};
                color: {text}; border: 1px solid {border}; min-height: 34px; }}
            QDialog#documentStudio QPushButton#studioToolbarAction {{ background: {surface};
                color: {text}; border: 1px solid transparent; border-radius: 4px;
                padding: 5px 9px; min-height: 26px; }}
            QDialog#documentStudio QPushButton#studioToolbarAction:hover {{ background: {hover};
                border-color: {border}; }}
            QDialog#documentStudio QPushButton#studioToolbarPrimary {{ background: {accent};
                color: #ffffff; border: 1px solid {accent}; border-radius: 4px;
                padding: 5px 9px; min-height: 26px; font-weight: 650; }}
            QDialog#documentStudio QPushButton#studioToolbarPrimary:disabled {{
                background: {panel}; color: {muted}; border-color: {border}; }}
            QLabel#studioTestResult {{ background: {table_alt}; color: {text};
                border: 1px solid {border}; border-radius: 6px; padding: 8px; }}
            QLabel#studioTestResult[validationState="valid"] {{ background: {success_bg};
                color: {success_text}; border: 1px solid {success_border}; font-weight: 700; }}
            QLabel#studioTestResult[validationState="invalid"] {{ background: {error_bg};
                color: {error_text}; border: 1px solid {error_text}; }}
            QLabel#studioResultDestination {{ background: {table_alt}; color: {text};
                border: 1px solid {border}; border-radius: 6px; padding: 9px; font-weight: 650; }}
            QDialog#documentStudio QSplitter::handle {{ background: {border}; }}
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
    def _color_for(
        cls, value: str, prop: str, selector: str, mode: str,
        transparent_button: bool = False,
    ) -> str:
        if mode == "smartfile":
            mode = "dark"
        value = value.lower()
        if not re.fullmatch(r"#[0-9a-f]{6}", value):
            return value
        lum, neutral = cls._luminance(value), cls._neutral(value)
        selector_lower = selector.lower()
        is_button = "qpushbutton" in selector_lower or "qtoolbutton" in selector_lower
        if "authbrandpanel" in selector_lower and prop in {"color", "selection-color"}:
            return value
        primary = any(token in selector_lower for token in (
            "primary", "capturepdfged", "documentsave", "documentcodeinterpret",
            "selected", "checked",
        ))
        if prop.startswith("border") or prop == "outline":
            if neutral:
                return "#354354" if mode == "dark" else "#cbd5e1"
            return value
        if prop in {"color", "selection-color"}:
            if is_button and mode == "light" and ":disabled" in selector_lower:
                return "#e2e8f0"
            if primary or (is_button and mode == "light" and not transparent_button):
                return "#ffffff"
            if neutral and lum > 0.82:
                return "#e5e7eb" if mode == "dark" else "#172033"
            if neutral and lum < 0.32:
                return "#172033" if mode == "light" else "#e5e7eb"
            return value
        if prop in {"background", "background-color", "alternate-background-color", "selection-background-color"}:
            if prop == "selection-background-color":
                return "#244a79" if mode == "dark" else "#dbeafe"
            if is_button and mode == "light":
                if ":disabled" in selector_lower:
                    return "#64748b"
                if ":hover" in selector_lower:
                    return "#3b4d63"
                if ":checked" in selector_lower or "checked" in selector_lower:
                    return "#244a79"
                if neutral:
                    return "#263445"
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
            is_button = "qpushbutton" in selector.lower() or "qtoolbutton" in selector.lower()
            transparent_button = is_button and re.search(
                r"(?:background|background-color)\s*:\s*(?:transparent|none)\b", body, re.IGNORECASE
            ) is not None
            for declaration in body.split(";"):
                if ":" not in declaration:
                    declarations.append(declaration)
                    continue
                prop, value = declaration.split(":", 1)
                prop = prop.strip()
                value = re.sub(
                    r"#[0-9a-fA-F]{6}",
                    lambda color: cls._color_for(
                        color.group(), prop, selector, mode,
                        transparent_button=transparent_button,
                    ),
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
        palette = QPalette(self.application.palette())
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(tokens["muted"]))
        self.application.setPalette(palette)
        stylesheet += self._semantic_stylesheet(tokens)
        stylesheet += self._documents_stylesheet(mode)
        stylesheet += self._capture_pdf_stylesheet(mode, accent)
        stylesheet += self._studio_stylesheet(mode, accent)
        stylesheet += f"""
            QPushButton#appearancePreviewAction {{ background: {accent}; color: #ffffff; border: none; padding: 8px 14px; }}
            QWidget#documentsView QPushButton#documentToolbarButton:checked {{ background: {accent}; color: #ffffff; }}
            QDialog[themeSurface="dialog"] {{ background: {tokens['window']}; color: {tokens['text']}; }}
            QDialog[themeSurface="dialog"] QLabel {{ background: transparent; color: {tokens['text']}; }}
            QDialog[themeSurface="dialog"] QLineEdit, QDialog[themeSurface="dialog"] QTextEdit,
            QDialog[themeSurface="dialog"] QComboBox, QDialog[themeSurface="dialog"] QTableWidget,
            QDialog[themeSurface="dialog"] QTreeWidget {{ background: {tokens['input']}; color: {tokens['text']}; border-color: {tokens['border']}; }}
            QDialog[themeSurface="dialog"] QLabel#documentCodeSectionTitle,
            QDialog[themeSurface="dialog"] QLabel#documentCodeInfoHeading,
            QDialog[themeSurface="dialog"] QLabel#documentCodeDestination,
            QDialog[themeSurface="dialog"] QCheckBox {{ color: {tokens['text']}; }}
            QDialog[themeSurface="dialog"] QLabel#documentCodeInfoHeading {{
                background: {tokens['surface_alt']}; border: 1px solid {tokens['border']}; }}
            QDialog[themeSurface="dialog"] QLabel#documentCodeDestination {{
                background: {tokens['surface_alt']}; border: 1px solid {tokens['border']}; }}
            QDialog[themeSurface="dialog"] QLabel#documentCodeResult[valid="true"] {{
                background: {tokens['surface_alt']}; border: 1px solid {tokens['border']};
                color: {tokens['text']}; }}
            QDialog[themeSurface="dialog"] QTableWidget#documentCodeFields,
            QDialog[themeSurface="dialog"] QTableWidget#documentCodeFields::item {{
                background: {tokens['surface']}; color: {tokens['text']}; }}
            QDialog[themeSurface="dialog"] QTableWidget#documentCodeFields::item:alternate {{
                background: {tokens['surface_alt']}; color: {tokens['text']}; }}
            QDialog[themeSurface="dialog"] QHeaderView::section {{
                background: {tokens['surface_alt']}; color: {tokens['text']}; border-color: {tokens['border']}; }}
        """
        self.application.setStyleSheet(stylesheet)
        self.application.setProperty("smartfileTheme", mode)
        self.application.setProperty("smartfileAccent", accent)
        self.changed.emit(self.theme, self.accent)
        self.icon_manager.refresh()
