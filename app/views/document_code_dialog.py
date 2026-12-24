from __future__ import annotations

from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QTextEdit)

from app.views.widgets.dialog_theme import apply_import_theme
from app.ui.icon_provider import IconProvider


class DocumentCodeDialog(QDialog):
    """Interpreta código organizacional e confirma inclusão sem editar metadados."""

    def __init__(self, pattern_service, organizations, *, folders_by_organization=None,
                 file_path=None, parent=None):
        super().__init__(parent)
        apply_import_theme(self)
        self.setWindowTitle("Adicionar documento ao SmartFile")
        self.setObjectName("documentCodeDialog")
        self.resize(680, 760)
        self.setMinimumSize(560, 600)
        self.pattern_service = pattern_service
        self.folders_by_organization = folders_by_organization or {}
        self.file_path = file_path
        self.interpretation = None

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        title_row = QHBoxLayout()
        mark = QLabel("＋"); mark.setObjectName("documentCodeMark")
        title = QLabel("Adicionar documento ao SmartFile"); title.setObjectName("dialogTitle")
        title_row.addWidget(mark); title_row.addWidget(title, 1)
        root.addLayout(title_row)

        self.mode = QComboBox(); self.mode.setObjectName("documentAddMode")
        self.mode.addItem("Inclusão convencional", "manual")
        self.mode.addItem("Por código documental", "automatic")
        self.mode.setCurrentIndex(self.mode.findData("automatic"))
        root.addWidget(QLabel("Forma de adicionar:")); root.addWidget(self.mode)

        identity = QFrame(); identity.setObjectName("documentCodeIdentity")
        identity_layout = QFormLayout(identity)
        identity_layout.setContentsMargins(12, 10, 12, 10)
        identity_layout.setSpacing(8)
        self.organization = QComboBox(); self.organization.setObjectName("documentCodeOrganization")
        for item in organizations:
            self.organization.addItem(item.name, item.id)
        identity_layout.addRow("Organização:", self.organization)
        self.folder = QComboBox(); self.folder.setObjectName("documentManualFolder")
        identity_layout.addRow("Pasta de destino:", self.folder)
        self.title_input = QLineEdit(); self.title_input.setPlaceholderText("Nome do documento")
        identity_layout.addRow("Título:", self.title_input)
        self.description = QTextEdit(); self.description.setMaximumHeight(70)
        self.description.setPlaceholderText("Descrição do documento")
        identity_layout.addRow("Descrição:", self.description)
        self.matched_pattern = QLineEdit(); self.matched_pattern.setObjectName("documentCodePattern")
        self.matched_pattern.setReadOnly(True)
        self.matched_pattern.setPlaceholderText("Identificado automaticamente após interpretar")
        identity_layout.addRow("Padrão identificado:", self.matched_pattern)
        root.addWidget(identity)


        code_title = QLabel("Código documental"); code_title.setObjectName("documentCodeSectionTitle")
        root.addWidget(code_title)
        code_row = QHBoxLayout()
        self.code = QLineEdit(); self.code.setObjectName("documentCodeInput")
        self.code.setPlaceholderText("Digite o código documental completo")
        self.interpret_button = QPushButton("Interpretar"); self.interpret_button.setObjectName("documentCodeInterpret")
        code_row.addWidget(self.code, 1); code_row.addWidget(self.interpret_button)
        root.addLayout(code_row)

        self.result = QLabel("Informe o código e selecione Interpretar.")
        self.result.setObjectName("documentCodeResult"); self.result.setWordWrap(True)
        root.addWidget(self.result)

        info = QFrame(); info.setObjectName("documentCodeInfo")
        self.info_frame = info
        info_layout = QVBoxLayout(info); info_layout.setContentsMargins(0, 0, 0, 0); info_layout.setSpacing(0)
        info_heading = QLabel("ⓘ  Informações interpretadas · somente leitura")
        info_heading.setObjectName("documentCodeInfoHeading"); info_layout.addWidget(info_heading)
        self.table = QTableWidget(0, 2); self.table.setObjectName("documentCodeFields")
        self.table.setHorizontalHeaderLabels(["Campo", "Valor"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setMinimumHeight(160)
        info_layout.addWidget(self.table, 1)
        root.addWidget(info, 1)

        self.destination = QLabel("▰  Destino ainda não identificado")
        self.destination.setObjectName("documentCodeDestination"); self.destination.setWordWrap(True)
        root.addWidget(self.destination)
        self.sync = QCheckBox("Sincronizar com a nuvem vinculada"); self.sync.setObjectName("documentCodeSync")
        self.sync.setChecked(True); root.addWidget(self.sync)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save)
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        save = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        save.setText("Adicionar ao SmartFile"); save.setObjectName("documentCodeSave"); save.setEnabled(False)
        IconProvider.apply(save, "import")
        root.addWidget(self.buttons)
        self.interpret_button.clicked.connect(self.interpret)
        self.code.textChanged.connect(self.invalidate)
        self.organization.currentIndexChanged.connect(self.invalidate)
        self.organization.currentIndexChanged.connect(self._load_folders)
        self.folder.currentIndexChanged.connect(self.invalidate)
        self.title_input.textChanged.connect(self.invalidate)
        self.mode.currentIndexChanged.connect(self._change_mode)
        self._load_folders()
        self._change_mode()
        self.buttons.rejected.connect(self.reject)
        self.buttons.accepted.connect(self.accept)

    def invalidate(self, *_):
        self.interpretation = None
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(False)
        self.result.setText("Código pendente de interpretação.")
        self.result.setProperty("valid", False)
        self.result.style().unpolish(self.result); self.result.style().polish(self.result)
        self.matched_pattern.clear()
        self.table.setRowCount(0)
        self.destination.setText("▰  Destino ainda não identificado")
        if self.mode.currentData() == "manual":
            self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(
                self.organization.currentData() is not None and self.folder.currentData() is not None
                and bool(self.title_input.text().strip()))

    def _load_folders(self, *_):
        self.folder.clear()
        organization_id = self.organization.currentData()
        folders = self.folders_by_organization.get(int(organization_id), []) if organization_id is not None else []
        by_id = {folder.id: folder for folder in folders}
        for folder in folders:
            names = [folder.name]; parent = by_id.get(folder.parent_id); seen = {folder.id}
            while parent and parent.id not in seen:
                seen.add(parent.id); names.insert(0, parent.name); parent = by_id.get(parent.parent_id)
            self.folder.addItem(" / ".join(names), folder.id)
        self.invalidate()

    def _change_mode(self, *_):
        manual = self.mode.currentData() == "manual"
        for widget in (self.folder, self.title_input, self.description):
            widget.setVisible(manual)
        for label in self.findChildren(QLabel):
            if label.text() in {"Pasta de destino:", "Título:", "Descrição:"}:
                label.setVisible(manual)
        self.matched_pattern.setVisible(not manual)
        self.code.setVisible(not manual)
        self.interpret_button.setVisible(not manual)
        for widget in (self.result, self.table, self.destination):
            widget.setVisible(not manual)
        self.findChild(QLabel, "documentCodeSectionTitle").setVisible(not manual)
        self.info_frame.setVisible(not manual)
        self.invalidate()

    def interpret(self):
        self.invalidate()
        try:
            organization_id = self.organization.currentData()
            if organization_id is None:
                raise ValueError("Selecione uma organização autorizada.")
            result = self.pattern_service.interpret(organization_id, self.code.text().strip())
            self.interpretation = result
            self.matched_pattern.setText(f"{result['pattern_key']} — v{result['pattern_version']} (publicado)")
            self.table.setRowCount(len(result["fields"]))
            for row, field in enumerate(result["fields"]):
                for column, value in enumerate((field["label"], str(field["value"]))):
                    item = QTableWidgetItem(value)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table.setItem(row, column, item)
            self.table.resizeColumnsToContents()
            self.table.setMinimumHeight(min(240, 38 + len(result["fields"]) * 30))
            generated = result.get("document_name")
            message = "Código válido · informações extraídas automaticamente do código."
            if generated:
                extension = Path(self.file_path).suffix.lower() if self.file_path else ""
                generated += extension
                message += f"\nNome documental: {generated}"
            self.result.setText(message)
            self.result.setProperty("valid", True)
            self.result.style().unpolish(self.result); self.result.style().polish(self.result)
            self.destination.setText(f"▰  Destino identificado\n{result['folder_name']} (ID: {result['folder_id']})")
            self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(True)
        except Exception as exc:
            self.result.setText(f"Código inválido · {exc}")

    def values(self):
        return {"mode": self.mode.currentData(), "organization_id": self.organization.currentData(),
                "folder_id": self.folder.currentData(), "title": self.title_input.text().strip(),
                "description": self.description.toPlainText().strip() or None,
                "code": self.code.text().strip(),
                "sync_cloud": self.sync.isChecked(), "interpretation": self.interpretation}
