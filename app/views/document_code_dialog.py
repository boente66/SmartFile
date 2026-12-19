from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QTextEdit, QWidget)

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
        self.active_patterns = []
        self.form_inputs = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        title_row = QHBoxLayout()
        mark = QLabel("＋"); mark.setObjectName("documentCodeMark")
        title = QLabel("Adicionar documento ao SmartFile"); title.setObjectName("dialogTitle")
        title_row.addWidget(mark); title_row.addWidget(title, 1)
        root.addLayout(title_row)

        self.mode = QComboBox(); self.mode.setObjectName("documentAddMode")
        self.mode.addItem("Formulário amigável", "form")
        self.mode.addItem("Automático · usar código documental", "automatic")
        self.mode.addItem("Manual · informar dados e pasta", "manual")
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
        self.pattern = QComboBox(); self.pattern.setObjectName("documentFriendlyPattern")
        identity_layout.addRow("Tipo de documento:", self.pattern)
        self.folder = QComboBox(); self.folder.setObjectName("documentManualFolder")
        identity_layout.addRow("Pasta de destino:", self.folder)
        self.title_input = QLineEdit(); self.title_input.setPlaceholderText("Nome do documento")
        identity_layout.addRow("Título:", self.title_input)
        self.description = QTextEdit(); self.description.setMaximumHeight(70)
        self.description.setPlaceholderText("Descrição do documento")
        identity_layout.addRow("Descrição:", self.description)
        self.title_preview = QLineEdit(); self.title_preview.setObjectName("documentFriendlyTitle")
        self.title_preview.setReadOnly(True)
        identity_layout.addRow("Título de apresentação:", self.title_preview)
        self.matched_pattern = QLineEdit(); self.matched_pattern.setObjectName("documentCodePattern")
        self.matched_pattern.setReadOnly(True)
        self.matched_pattern.setPlaceholderText("Identificado automaticamente após interpretar")
        identity_layout.addRow("Padrão identificado:", self.matched_pattern)
        root.addWidget(identity)

        self.form_frame = QFrame(); self.form_frame.setObjectName("documentFriendlyForm")
        self.form_layout = QFormLayout(self.form_frame)
        self.form_layout.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.form_frame)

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
        self.organization.currentIndexChanged.connect(self._load_patterns)
        self.pattern.currentIndexChanged.connect(self._build_friendly_form)
        self.folder.currentIndexChanged.connect(self.invalidate)
        self.title_input.textChanged.connect(self.invalidate)
        self.mode.currentIndexChanged.connect(self._change_mode)
        self._load_folders()
        self._load_patterns()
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
        form = self.mode.currentData() == "form"
        for widget in (self.folder, self.title_input, self.description):
            widget.setVisible(manual)
        for label in self.findChildren(QLabel):
            if label.text() in {"Pasta de destino:", "Título:", "Descrição:"}:
                label.setVisible(manual)
            elif label.text() == "Tipo de documento:":
                label.setVisible(form)
            elif label.text() == "Título de apresentação:":
                label.setVisible(form)
        self.matched_pattern.setVisible(not manual and not form)
        self.code.setVisible(not manual and not form)
        self.interpret_button.setVisible(not manual and not form)
        for widget in (self.result, self.table, self.destination):
            widget.setVisible(not manual)
        self.pattern.setVisible(form)
        self.title_preview.setVisible(form)
        self.form_frame.setVisible(form)
        self.code.setReadOnly(form)
        self.findChild(QLabel, "documentCodeSectionTitle").setVisible(not manual and not form)
        self.info_frame.setVisible(not manual and not form)
        if form:
            self._build_friendly_form()
        self.invalidate()

    def _load_patterns(self, *_):
        self.pattern.blockSignals(True)
        self.pattern.clear()
        self.active_patterns = []
        organization_id = self.organization.currentData()
        if organization_id is not None:
            try:
                self.active_patterns = self.pattern_service.active_patterns(int(organization_id))
            except Exception as exc:
                self.result.setText(str(exc))
        for item in self.active_patterns:
            definition = item["definition"]
            presentation = definition.get("presentation", {})
            label = presentation.get("name") or item["pattern_key"]
            self.pattern.addItem(f"{label} · v{item['version']}", item["id"])
        self.pattern.blockSignals(False)
        form_index = self.mode.findData("form")
        has_friendly_form = any(
            bool(item["definition"].get("presentation", {}).get("fields"))
            for item in self.active_patterns
        )
        self.mode.model().item(form_index).setEnabled(has_friendly_form)
        if has_friendly_form:
            self.mode.setCurrentIndex(form_index)
        elif self.mode.currentData() == "form":
            self.mode.setCurrentIndex(self.mode.findData("automatic"))
        self._build_friendly_form()

    def _build_friendly_form(self, *_):
        while self.form_layout.rowCount():
            self.form_layout.removeRow(0)
        self.form_inputs = {}
        pattern = next((item for item in self.active_patterns
                        if item["id"] == self.pattern.currentData()), None)
        if pattern is None:
            return
        definition = pattern["definition"]
        engine = self.pattern_service._engine_definition(
            definition, pattern["pattern_key"], pattern["version"],
        )
        presentation = definition.get("presentation", {})
        config_fields = presentation.get("fields", {})
        order = presentation.get("field_order", list(engine.fields))
        for key in order:
            field = engine.fields[key]
            config = config_fields.get(key, {})
            fixed = config.get("fixed_value", config.get("default_value"))
            kind = field["type"]
            if "allowed_values" in field:
                widget = QComboBox()
                labels = config.get("value_labels", {})
                for value in field["allowed_values"]:
                    widget.addItem(labels.get(str(value), str(value)), str(value))
                if fixed is not None:
                    index = widget.findData(fixed)
                    if index >= 0:
                        widget.setCurrentIndex(index)
            else:
                widget = QLineEdit()
                if fixed is not None:
                    widget.setText(fixed)
                elif kind == "date":
                    widget.setPlaceholderText(field.get("format", "Data"))
                elif kind == "int":
                    widget.setPlaceholderText("Número inteiro")
                else:
                    widget.setPlaceholderText("Informe o valor")
            if fixed is not None or config.get("editable", True) is False:
                widget.setEnabled(False)
            if config.get("visible", True):
                self.form_layout.addRow(config.get("label", key), widget)
                if config.get("help_text"):
                    hint = QLabel(config["help_text"]); hint.setWordWrap(True)
                    self.form_layout.addRow("", hint)
            self.form_inputs[key] = (widget, config, field)
            if isinstance(widget, QLineEdit):
                widget.textChanged.connect(self._update_friendly_preview)
            else:
                widget.currentIndexChanged.connect(self._update_friendly_preview)
        self._update_friendly_preview()

    def _form_segment(self, key):
        widget, config, _field = self.form_inputs[key]
        fixed = config.get("fixed_value", config.get("default_value"))
        if fixed is not None:
            return fixed
        return widget.currentData() if isinstance(widget, QComboBox) else widget.text().strip()

    def _update_friendly_preview(self, *_):
        pattern = next((item for item in self.active_patterns
                        if item["id"] == self.pattern.currentData()), None)
        if pattern is None:
            self.invalidate()
            return
        definition = pattern["definition"]
        engine = self.pattern_service._engine_definition(
            definition, pattern["pattern_key"], pattern["version"],
        )
        try:
            code = engine.separator.join(str(self._form_segment(key) or "") for key in engine.fields)
        except Exception:
            self.invalidate()
            return
        self.code.setText(code)
        presentation = definition.get("presentation", {})
        title = presentation.get("document_title_template") or presentation.get("name") or pattern["pattern_key"]
        for key, value in zip(engine.fields, code.split(engine.separator)):
            title = title.replace("{" + key + "}", value)
        self.title_preview.setText(title)
        if code and all(self._form_segment(key) for key in engine.fields if engine.fields[key].get("required", True)):
            self.interpret()
            if self.interpretation and self.interpretation["pattern_key"] != pattern["pattern_key"]:
                self.invalidate()
                self.result.setText("O código corresponde a outro padrão ativo.")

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
            self.result.setText("Código válido · informações extraídas automaticamente do código.")
            self.result.setProperty("valid", True)
            self.result.style().unpolish(self.result); self.result.style().polish(self.result)
            self.destination.setText(f"▰  Destino identificado\n{result['folder_name']} (ID: {result['folder_id']})")
            self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(True)
        except Exception as exc:
            self.result.setText(f"Código inválido · {exc}")

    def values(self):
        return {"mode": self.mode.currentData(), "organization_id": self.organization.currentData(),
                "folder_id": self.folder.currentData(), "title": self.title_input.text().strip(),
                "friendly_title": self.title_preview.text().strip() or None,
                "description": self.description.toPlainText().strip() or None,
                "code": self.code.text().strip(),
                "sync_cloud": self.sync.isChecked(), "interpretation": self.interpretation}
