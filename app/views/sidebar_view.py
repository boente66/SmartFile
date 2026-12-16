from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QSizePolicy
)
from PyQt6.QtCore import pyqtSignal as Signal, Qt, QSize, QEvent
from app.i18n.translator import tr

from app.ui.icon_provider import IconProvider


class SidebarView(QWidget):
    """
    Sidebar principal da aplicação.
    Apenas emite sinais indicando a ferramenta selecionada.
    """

    tool_selected = Signal(str)

    def __init__(self):
        super().__init__()

        self._buttons = {}

        self._request_count = 0
        self._setup_ui()
        self._retranslate()

    # -------------------------
    # UI setup
    # -------------------------
    def _setup_ui(self):

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        title = QLabel("SmartFile")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        title.setStyleSheet("font-weight:bold;font-size:18px;")
        title.setObjectName("sidebarTitle")
        layout.addWidget(title)

        subtitle = QLabel("Mini GED")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignLeft)
        subtitle.setObjectName("sidebarSubtitle")
        layout.addWidget(subtitle)

        section = QLabel("FERRAMENTAS")
        self.section = section
        section.setAlignment(Qt.AlignmentFlag.AlignLeft)
        section.setObjectName("sidebarSection")
        layout.addWidget(section)

        self._add_button(layout, "Documentos", "documents")
        self._add_button(layout, "Converter", "converter")
        self._add_button(layout, "Captura e PDF", "capture_pdf")
        self._add_button(layout, "Solicitações e Entregas", "deliveries")

        layout.addStretch()

    # -------------------------
    # Helpers
    # -------------------------
    def _add_button(self, layout, text: str, tool_name: str):

        button = QPushButton(text)
        button.setObjectName("sidebarButton")
        IconProvider.apply(
            button, tool_name, QSize(20, 20), color="#475569"
        )

        button.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed
        )

        button.clicked.connect(
            lambda: self._on_button_clicked(tool_name)
        )

        layout.addWidget(button)

        self._buttons[tool_name] = button

    def _on_button_clicked(self, tool_name: str):

        self.set_active_tool(tool_name)

        self.tool_selected.emit(tool_name)

    # -------------------------
    # Highlight ativo
    # -------------------------
    def set_active_tool(self, tool_name: str):

        if tool_name in {"pdf", "scanner"}:
            tool_name = "capture_pdf"

        for name, button in self._buttons.items():

            if name == tool_name:
                button.setProperty("selected", True)
                IconProvider.apply(
                    button, name, QSize(20, 20), color="#1769e8"
                )
            else:
                button.setProperty("selected", False)
                IconProvider.apply(
                    button, name, QSize(20, 20), color="#475569"
                )

        for button in self._buttons.values():
            button.style().unpolish(button)
            button.style().polish(button)

    def apply_profile_features(self, feature_set) -> None:
        """Remove fluxos empresariais da UI quando eles não pertencem ao perfil."""
        deliveries = self._buttons.get("deliveries")
        if deliveries is not None:
            deliveries.setVisible(
                feature_set.profile_code == "BUSINESS"
                and feature_set.has("document_requests")
            )

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.LanguageChange and hasattr(self, 'section'):
            self._retranslate()

    def _retranslate(self):
        self.section.setText(tr('FERRAMENTAS'))
        for key, text in (('documents', 'Documentos'), ('converter', 'Converter'), ('capture_pdf', 'Captura e PDF')):
            self._buttons[key].setText(tr(text))
        self.set_request_badge(self._request_count)

    def set_request_badge(self, count):
        self._request_count = count
        button = self._buttons.get('deliveries')
        if button is not None:
            button.setText(tr('Solicitações e Entregas') + (f' · {count}' if count else ''))
