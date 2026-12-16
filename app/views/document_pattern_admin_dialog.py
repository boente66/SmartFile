from __future__ import annotations

import json

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QTextEdit, QVBoxLayout)

from app.views.widgets.dialog_theme import apply_import_theme


class DocumentPatternAdminDialog(QDialog):
    """Editor JSON de publicação e histórico de padrões da organização."""

    def __init__(self, pattern_service, organizations, parent=None):
        super().__init__(parent)
        apply_import_theme(self)
        self.pattern_service = pattern_service
        self.setWindowTitle("SmartFile Studio — Padrões publicados")
        self.resize(860, 700)
        root = QVBoxLayout(self)
        form = QFormLayout()
        self.organization = QComboBox()
        for organization in organizations:
            self.organization.addItem(organization.name, organization.id)
        self.pattern_key = QLineEdit()
        self.pattern_key.setPlaceholderText("Ex.: rh.rescisao")
        form.addRow("Organização:", self.organization)
        form.addRow("Identificador do padrão:", self.pattern_key)
        root.addLayout(form)
        root.addWidget(QLabel("Definição JSON — publicar cria uma versão imutável:"))
        self.definition = QTextEdit()
        self.definition.setPlaceholderText('{"folder_id": 25, "fields": [{"key": "employee", "label": "Matrícula", "type": "integer"}]}')
        self.definition.setMinimumHeight(180)
        root.addWidget(self.definition)
        actions = QHBoxLayout()
        self.publish_button = QPushButton("Publicar nova versão")
        self.refresh_button = QPushButton("Atualizar histórico")
        self.deactivate_button = QPushButton("Desativar selecionado")
        actions.addWidget(self.publish_button); actions.addWidget(self.refresh_button)
        actions.addWidget(self.deactivate_button); actions.addStretch()
        root.addLayout(actions)
        self.status = QLabel(""); self.status.setWordWrap(True); root.addWidget(self.status)
        self.history = QTableWidget(0, 5)
        self.history.setHorizontalHeaderLabels(["Padrão", "Versão", "Estado", "SHA-256", "Publicado em (UTC)"])
        self.history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.history, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.accept)
        root.addWidget(buttons)
        self.publish_button.clicked.connect(self.publish)
        self.refresh_button.clicked.connect(self.refresh_history)
        self.deactivate_button.clicked.connect(self.deactivate_selected)
        self.organization.currentIndexChanged.connect(self.refresh_history)
        self.refresh_history()

    def publish(self):
        try:
            definition = json.loads(self.definition.toPlainText())
            result = self.pattern_service.publish(self.organization.currentData(),
                self.pattern_key.text().strip(), definition)
            self.status.setText(f"Versão {result['version']} publicada. SHA-256: {result['definition_sha256']}")
            self.refresh_history()
        except Exception as exc:
            self.status.setText(f"Publicação recusada: {exc}")

    def refresh_history(self, *_):
        try:
            records = self.pattern_service.history(self.organization.currentData())
            self.history.setRowCount(len(records))
            for row, item in enumerate(records):
                values = (item["pattern_key"], str(item["version"]), item["status"],
                          item["definition_sha256"], item["published_at"])
                for column, value in enumerate(values):
                    cell = QTableWidgetItem(value)
                    if column == 0: cell.setData(Qt.ItemDataRole.UserRole, item["id"])
                    self.history.setItem(row, column, cell)
            self.history.resizeColumnsToContents()
        except Exception as exc:
            self.status.setText(f"Não foi possível carregar o histórico: {exc}")

    def deactivate_selected(self):
        row = self.history.currentRow()
        if row < 0:
            self.status.setText("Selecione uma versão ativa no histórico.")
            return
        pattern_id = self.history.item(row, 0).data(Qt.ItemDataRole.UserRole)
        try:
            self.pattern_service.deactivate(self.organization.currentData(), pattern_id)
            self.status.setText("Padrão desativado; o histórico permanece preservado.")
            self.refresh_history()
        except Exception as exc:
            self.status.setText(f"Não foi possível desativar o padrão: {exc}")
