from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout)

from app.views.widgets.dialog_theme import apply_import_theme


class DocumentCodeDialog(QDialog):
    """Interpreta código organizacional e confirma inclusão sem editar metadados."""

    def __init__(self, pattern_service, organizations, *, file_path=None, parent=None):
        super().__init__(parent)
        apply_import_theme(self)
        self.setWindowTitle("Adicionar documento ao SmartFile")
        self.resize(640, 580)
        self.pattern_service = pattern_service
        self.file_path = file_path
        self.interpretation = None
        root = QVBoxLayout(self)
        title = QLabel("Adicionar documento ao SmartFile"); title.setObjectName("dialogTitle")
        root.addWidget(title)
        form = QFormLayout()
        self.organization = QComboBox()
        for item in organizations:
            self.organization.addItem(item.name, item.id)
        form.addRow("Organização:", self.organization)
        root.addLayout(form)
        root.addWidget(QLabel("Código documental:"))
        code_row = QHBoxLayout()
        self.code = QLineEdit(); self.code.setPlaceholderText("Informe o código documental")
        self.interpret_button = QPushButton("Interpretar")
        code_row.addWidget(self.code, 1); code_row.addWidget(self.interpret_button)
        root.addLayout(code_row)
        self.result = QLabel("Informe o código e selecione Interpretar.")
        self.result.setWordWrap(True); root.addWidget(self.result)
        self.table = QTableWidget(0, 2); self.table.setHorizontalHeaderLabels(["Campo", "Valor"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.table)
        self.destination = QLabel("Destino ainda não identificado")
        self.destination.setWordWrap(True); root.addWidget(self.destination)
        self.sync = QCheckBox("Sincronizar com a nuvem vinculada"); self.sync.setChecked(True)
        root.addWidget(self.sync)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save)
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Adicionar ao GED")
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(False)
        root.addWidget(self.buttons)
        self.interpret_button.clicked.connect(self.interpret)
        self.code.textChanged.connect(self.invalidate)
        self.organization.currentIndexChanged.connect(self.invalidate)
        self.buttons.rejected.connect(self.reject)
        self.buttons.accepted.connect(self.accept)

    def invalidate(self, *_):
        self.interpretation = None
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(False)
        self.result.setText("Código pendente de interpretação.")
        self.table.setRowCount(0)
        self.destination.setText("Destino ainda não identificado")

    def interpret(self):
        self.invalidate()
        try:
            organization_id = self.organization.currentData()
            result = self.pattern_service.interpret(organization_id, self.code.text().strip())
            self.interpretation = result
            self.table.setRowCount(len(result["fields"]))
            for row, field in enumerate(result["fields"]):
                for column, value in enumerate((field["label"], str(field["value"]))):
                    item = QTableWidgetItem(value)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table.setItem(row, column, item)
            self.table.resizeColumnsToContents()
            self.result.setText("Código válido — interpretado conforme o padrão publicado.")
            self.destination.setText(f"Destino identificado: {result['folder_name']} (ID: {result['folder_id']})")
            self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(True)
        except Exception as exc:
            self.result.setText(f"Código inválido: {exc}")

    def values(self):
        return {"organization_id": self.organization.currentData(), "code": self.code.text().strip(),
                "sync_cloud": self.sync.isChecked(), "interpretation": self.interpretation}
