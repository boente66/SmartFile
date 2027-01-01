from __future__ import annotations

import json

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QMessageBox, QInputDialog, QSplitter, QTabWidget, QTableWidget, QTableWidgetItem, QTextEdit,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.ui.icon_provider import IconProvider
from app.views.studio_components import BindingDialog, EMPTY_BINDING, JsonEditor
from app.utils.jsonc import MAX_JSON, loads_jsonc


class DocumentStudioDialog(QDialog):
    """Workspace for draft editing, dry runs, validation and immutable publishing."""

    FOLDER_ROLE = Qt.ItemDataRole.UserRole
    DRAFT_ROLE = Qt.ItemDataRole.UserRole + 1

    TEXT = {
        "pt_BR": {
            "title": "SmartFile Studio", "subtitle": "Administração de padrões documentais — criação, ensaio, validação e publicação",
            "drafts": "Rascunhos e ensaios", "published": "Padrões publicados", "history": "Histórico e auditoria",
            "organization": "Organização", "folders": "Pastas da organização", "draft_list": "Rascunhos",
            "name": "Identificador do padrão", "json": "Padrão (JSONC)", "preview": "Visualização",
            "test": "Ensaio do padrão", "code": "Código documental", "run": "Executar ensaio",
            "save": "Salvar rascunho", "validate": "Validar", "publish_action": "Publicar padrão",
            "new": "Novo rascunho", "destination": "Destino", "unbound": "Clique com o botão esquerdo em uma pasta para vinculá-la",
            "draft_name_prompt": "Nome do rascunho (identificador do padrão):",
            "fields": "Informações interpretadas", "indices": "Índices aplicados", "success": "Ensaio aprovado",
            "invalid": "Ensaio recusado", "empty_code": "Informe o código documental para executar o ensaio.",
            "choose_draft": "Selecione um rascunho ou crie um novo.", "saved": "Rascunho salvo (revisão {revision}).",
            "choose_pattern": "Selecione um padrão publicado para desativar.",
            "validated": "Padrão válido. Destino: {folder} (ID: {folder_id}).",
            "validated_destinations": "Padrão válido. {count} destino(s) configurado(s).",
            "confirm_publish": "Publicar este padrão e ativá-lo para novas inclusões? A versão anterior será preservada no histórico.",
            "active": "Ativo", "inactive": "Inativo",
            "new_subfolder": "Nova subpasta", "folder_name": "Nome da subpasta:",
            "published_ok": "Padrão publicado como versão {version}.", "no_drafts": "Nenhum rascunho nesta organização.",
            "deactivate": "Desativar selecionado", "refresh": "Atualizar", "status": "Estado",
            "version": "Versão", "hash": "SHA-256", "published_at": "Publicado em (UTC)",
            "updated_at": "Atualizado em (UTC)", "test_hint": "O ensaio não publica nem grava documentos.",
            "json_error": "JSON inválido: {error}", "audit_action": "Ação", "user": "Usuário",
            "date": "Data (UTC)", "pattern": "Padrão", "key": "Chave", "label": "Rótulo",
            "type": "Tipo", "field": "Campo", "value": "Valor", "audit_section": "Eventos de auditoria",
            "draft_placeholder": "Cole ou edite a definição JSON do padrão.",
            "validate_before_publish": "Valide a definição atual antes de publicar.",
        },
        "en": {
            "title": "SmartFile Studio", "subtitle": "Document pattern administration — creation, dry run, validation and publishing",
            "drafts": "Drafts and tests", "published": "Published patterns", "history": "History and audit",
            "organization": "Organization", "folders": "Organization folders", "draft_list": "Drafts",
            "name": "Pattern identifier", "json": "Pattern (JSONC)", "preview": "Preview",
            "test": "Pattern dry run", "code": "Document code", "run": "Run test",
            "save": "Save draft", "validate": "Validate", "publish_action": "Publish pattern",
            "new": "New draft", "destination": "Destination", "unbound": "Left-click a folder to bind it",
            "draft_name_prompt": "Draft name (pattern identifier):",
            "fields": "Interpreted information", "indices": "Applied indexes", "success": "Test passed",
            "invalid": "Test rejected", "empty_code": "Enter a document code to run the test.",
            "choose_draft": "Select a draft or create a new one.", "saved": "Draft saved (revision {revision}).",
            "choose_pattern": "Select a published pattern to deactivate.",
            "validated": "Pattern is valid. Destination: {folder} (ID: {folder_id}).",
            "validated_destinations": "Pattern is valid. {count} destination(s) configured.",
            "confirm_publish": "Publish this pattern and activate it for new imports? The previous version will remain in history.",
            "active": "Active", "inactive": "Inactive",
            "new_subfolder": "New subfolder", "folder_name": "Subfolder name:",
            "published_ok": "Pattern published as version {version}.", "no_drafts": "No drafts in this organization.",
            "deactivate": "Deactivate selected", "refresh": "Refresh", "status": "Status",
            "version": "Version", "hash": "SHA-256", "published_at": "Published at (UTC)",
            "updated_at": "Updated at (UTC)", "test_hint": "The test does not publish or save documents.",
            "json_error": "Invalid JSON: {error}", "audit_action": "Action", "user": "User",
            "date": "Date (UTC)", "pattern": "Pattern", "key": "Key", "label": "Label",
            "type": "Type", "field": "Field", "value": "Value", "audit_section": "Audit events",
            "draft_placeholder": "Paste or edit the pattern JSON definition.",
            "validate_before_publish": "Validate the current definition before publishing.",
        },
        "es": {
            "title": "SmartFile Studio", "subtitle": "Administración de patrones documentales — creación, ensayo, validación y publicación",
            "drafts": "Borradores y pruebas", "published": "Patrones publicados", "history": "Historial y auditoría",
            "organization": "Organización", "folders": "Carpetas de la organización", "draft_list": "Borradores",
            "name": "Identificador del patrón", "json": "Patrón (JSONC)", "preview": "Vista previa",
            "test": "Prueba del patrón", "code": "Código documental", "run": "Ejecutar prueba",
            "save": "Guardar borrador", "validate": "Validar", "publish_action": "Publicar patrón",
            "new": "Nuevo borrador", "destination": "Destino", "unbound": "Haz clic izquierdo en una carpeta para vincularla",
            "draft_name_prompt": "Nombre del borrador (identificador del patrón):",
            "fields": "Información interpretada", "indices": "Índices aplicados", "success": "Prueba aprobada",
            "invalid": "Prueba rechazada", "empty_code": "Introduce el código documental para ejecutar la prueba.",
            "choose_draft": "Selecciona un borrador o crea uno nuevo.", "saved": "Borrador guardado (revisión {revision}).",
            "choose_pattern": "Selecciona un patrón publicado para desactivar.",
            "validated": "Patrón válido. Destino: {folder} (ID: {folder_id}).",
            "validated_destinations": "Patrón válido. {count} destino(s) configurado(s).",
            "confirm_publish": "¿Publicar y activar este patrón para nuevas inclusiones? La versión anterior se conservará en el historial.",
            "active": "Activo", "inactive": "Inactivo",
            "new_subfolder": "Nueva subcarpeta", "folder_name": "Nombre de la subcarpeta:",
            "published_ok": "Patrón publicado como versión {version}.", "no_drafts": "No hay borradores en esta organización.",
            "deactivate": "Desactivar seleccionado", "refresh": "Actualizar", "status": "Estado",
            "version": "Versión", "hash": "SHA-256", "published_at": "Publicado (UTC)",
            "updated_at": "Actualizado (UTC)", "test_hint": "La prueba no publica ni guarda documentos.",
            "json_error": "JSON no válido: {error}", "audit_action": "Acción", "user": "Usuario",
            "date": "Fecha (UTC)", "pattern": "Patrón", "key": "Clave", "label": "Etiqueta",
            "type": "Tipo", "field": "Campo", "value": "Valor", "audit_section": "Eventos de auditoría",
            "draft_placeholder": "Pega o edita la definición JSON del patrón.",
            "validate_before_publish": "Valida la definición actual antes de publicar.",
        },
    }

    def __init__(self, pattern_service, document_service, organizations, parent=None):
        super().__init__(parent)
        self.pattern_service = pattern_service
        self.document_service = document_service
        self.organizations = organizations
        self.context = pattern_service.context
        self.organization_id = None
        self.draft_id = None
        self.draft_revision = None
        self._validated_signature = None
        self.folder_names = {}
        self.bindings = {}
        self.selected_folder_id = None
        self._language = self._load_language()
        self.setWindowTitle(self._t("title"))
        self.setObjectName("documentStudio")
        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        width = min(1360, available.width() - 32) if available else 1200
        height = min(760, available.height() - 32) if available else 700
        self.setMinimumSize(min(800, max(640, width)), min(500, max(420, height)))
        self.resize(max(self.minimumWidth(), width), max(self.minimumHeight(), height))
        self._build_ui()
        self._load_organizations()

    def _load_language(self):
        user = getattr(self.context, "current_user", None)
        if user is None:
            return "pt_BR"
        row = self.pattern_service.database.fetch_one(
            "SELECT language FROM user_preferences WHERE user_id=?", (user.id,))
        language = row["language"] if row else "pt_BR"
        return language if language in self.TEXT else "pt_BR"

    def _t(self, key, **values):
        return self.TEXT[self._language][key].format(**values)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.tabs = QTabWidget(); self.tabs.setObjectName("studioSections")
        self.tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.tabs.tabBar().setObjectName("studioSectionTabs")
        root.addWidget(self.tabs, 1)
        self.draft_tab = QWidget(); self._build_draft_tab()
        self.tabs.addTab(self.draft_tab, self._t("drafts"))
        self.published_tab = QWidget(); self._build_published_tab()
        self.tabs.addTab(self.published_tab, self._t("published"))
        self.history_tab = QWidget(); self._build_history_tab()
        self.tabs.addTab(self.history_tab, self._t("history"))
        self.tabs.tabBar().hide()
        toolbar = QFrame(); toolbar.setObjectName("studioToolbar")
        actions = QHBoxLayout(toolbar); actions.setContentsMargins(8, 5, 8, 5); actions.setSpacing(5)
        self.toolbar_new = QPushButton("Novo"); IconProvider.apply(self.toolbar_new, "new"); self.toolbar_new.setObjectName("studioToolbarAction")
        self.toolbar_save = QPushButton("Salvar"); IconProvider.apply(self.toolbar_save, "save"); self.toolbar_save.setObjectName("studioToolbarAction")
        self.toolbar_validate = QPushButton("Validar"); IconProvider.apply(self.toolbar_validate, "certificate"); self.toolbar_validate.setObjectName("studioToolbarAction")
        self.toolbar_publish = QPushButton("Publicar"); IconProvider.apply(self.toolbar_publish, "cloud_sync"); self.toolbar_publish.setObjectName("studioToolbarPrimary")
        self.toolbar_test = QPushButton("Ensaiar"); IconProvider.apply(self.toolbar_test, "play"); self.toolbar_test.setObjectName("studioToolbarAction")
        for button in (self.toolbar_new, self.toolbar_save, self.toolbar_validate,
                       self.toolbar_test, self.toolbar_publish):
            actions.addWidget(button)
        actions.addStretch(1)
        self.toolbar_published = QPushButton("Padrões publicados")
        self.toolbar_history = QPushButton("Histórico e auditoria")
        IconProvider.apply(self.toolbar_published, "documents")
        IconProvider.apply(self.toolbar_history, "history")
        self.toolbar_published.setObjectName("studioToolbarAction")
        self.toolbar_history.setObjectName("studioToolbarAction")
        actions.addWidget(self.toolbar_published); actions.addWidget(self.toolbar_history)
        root.insertWidget(0, toolbar)
        self.toolbar_new.clicked.connect(lambda: (self.tabs.setCurrentWidget(self.draft_tab), self._create_draft()))
        self.toolbar_save.clicked.connect(lambda: (self.tabs.setCurrentWidget(self.draft_tab), self._save_draft()))
        self.toolbar_validate.clicked.connect(lambda: (self.tabs.setCurrentWidget(self.draft_tab), self._validate()))
        self.toolbar_publish.clicked.connect(lambda: (self.tabs.setCurrentWidget(self.draft_tab), self._publish()))
        self.toolbar_test.clicked.connect(lambda: (self.tabs.setCurrentWidget(self.draft_tab), self._run_test()))
        self.toolbar_published.clicked.connect(lambda: self.tabs.setCurrentWidget(self.published_tab))
        self.toolbar_history.clicked.connect(lambda: self.tabs.setCurrentWidget(self.history_tab))

    def _build_draft_tab(self):
        root = QVBoxLayout(self.draft_tab)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)
        columns = QSplitter(Qt.Orientation.Horizontal)
        columns.setObjectName("studioWorkbench")
        columns.setChildrenCollapsible(True)
        columns.setHandleWidth(6)
        root.addWidget(columns, 1)
        left = QFrame(); left.setObjectName("studioExplorer"); left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 8, 8)
        explorer_heading = QLabel("⌄  " + self._t("drafts")); explorer_heading.setObjectName("studioExplorerHeading")
        left_layout.addWidget(explorer_heading)
        self.organization = QComboBox(); self.organization.setObjectName("studioOrganization")
        self.organization.setToolTip(self._t("organization")); left_layout.addWidget(self.organization)
        self.search = QLineEdit(); self.search.setObjectName("studioSearch")
        self.search.setPlaceholderText("⌕  Buscar..."); left_layout.addWidget(self.search)
        self.tree = _StudioTree(); self.tree.setHeaderHidden(True); self.tree.setObjectName("studioTree")
        left_layout.addWidget(self.tree, 1)
        self.new_subfolder_button = QPushButton(self._t("new_subfolder"))
        self.new_subfolder_button.setObjectName("studioNewSubfolder")
        self.new_subfolder_button.clicked.connect(self._create_subfolder)
        left_layout.addWidget(self.new_subfolder_button)
        self.configure_indexes_button = QPushButton("Editar índices da pasta")
        self.configure_indexes_button.setObjectName("studioConfigureIndexes")
        self.configure_indexes_button.setEnabled(False)
        left_layout.addWidget(self.configure_indexes_button)
        self.new_draft_button = QPushButton(self._t("new")); self.new_draft_button.setObjectName("studioNewDraft")
        left_layout.addWidget(self.new_draft_button)
        columns.addWidget(left)

        center = QFrame(); center.setObjectName("studioEditorPane"); center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0); center_layout.setSpacing(0)
        self.editor_file_tab = QLabel("◇  untitled.json"); self.editor_file_tab.setObjectName("studioEditorFileTab")
        center_layout.addWidget(self.editor_file_tab)
        self.pattern_key = QLineEdit(); self.pattern_key.setPlaceholderText(self._t("name"))
        self.pattern_key.setObjectName("studioPatternKey")
        self.editor_tabs = QTabWidget()
        self.editor_tabs.tabBar().setObjectName("studioEditorTabs")
        self.definition = JsonEditor(); self.definition.setObjectName("studioJsonEditor")
        self.json_highlighter = self.definition.highlighter
        self.definition.setPlaceholderText(self._t("draft_placeholder"))
        self.editor_tabs.addTab(self.definition, self._t("json"))
        preview_page = QWidget(); preview_layout = QVBoxLayout(preview_page)
        self.definition_preview = QTableWidget(0, 3)
        self.definition_preview.setHorizontalHeaderLabels([self._t("key"), self._t("label"), self._t("type")])
        self.definition_preview.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.definition_preview.horizontalHeader().setStretchLastSection(True)
        preview_layout.addWidget(self.definition_preview)
        self.destination_label = QLabel(self._t("unbound")); self.destination_label.setWordWrap(True)
        preview_layout.addWidget(self.destination_label)
        self.editor_tabs.addTab(preview_page, self._t("preview"))
        center_layout.addWidget(self.editor_tabs, 1)
        self.editor_status = QLabel("JSONC editável · a execução usa a representação JSON validada")
        self.editor_status.setObjectName("studioEditorStatus")
        center_layout.addWidget(self.editor_status)
        columns.addWidget(center)

        right = QWidget(); right.setObjectName("studioTestPanel"); right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0); right_layout.setSpacing(0)
        self.result_tabs = QTabWidget(); self.result_tabs.setObjectName("studioResultTabs")
        assay = QWidget(); assay_layout = QVBoxLayout(assay)
        assay_layout.setContentsMargins(12, 10, 12, 10); assay_layout.setSpacing(7)
        title = QLabel(self._t("code") + " (ensaio)"); title.setObjectName("studioPanelTitle"); assay_layout.addWidget(title)
        code_row = QHBoxLayout(); self.code = QLineEdit(); self.code.setObjectName("studioTestCode")
        self.code.setPlaceholderText("65_RH_4_1024_RESCISAO_01012024_01122026")
        code_row.addWidget(self.code, 1)
        self.run_test_button = QPushButton(self._t("run")); self.run_test_button.setObjectName("studioRunTest")
        IconProvider.apply(self.run_test_button, "play")
        code_row.addWidget(self.run_test_button); assay_layout.addLayout(code_row)
        self.test_hint = QLabel(self._t("test_hint")); self.test_hint.setWordWrap(True); self.test_hint.setVisible(False); assay_layout.addWidget(self.test_hint)
        self.test_result = QLabel(self._t("choose_draft")); self.test_result.setWordWrap(True)
        self.test_result.setObjectName("studioTestResult"); assay_layout.addWidget(self.test_result)
        assay_layout.addWidget(QLabel("⌄  Índices de classificação"))
        self.result_indices_table = QTableWidget(0, 3)
        self.result_indices_table.setObjectName("studioClassificationResults")
        self.result_indices_table.setHorizontalHeaderLabels(["Campo", "Valor", "Origem"])
        self.result_indices_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.result_indices_table.verticalHeader().hide()
        self.result_indices_table.verticalHeader().setDefaultSectionSize(26)
        self.result_indices_table.horizontalHeader().setFixedHeight(28)
        self.result_indices_table.horizontalHeader().setStretchLastSection(True)
        self.result_indices_table.setColumnWidth(0, 140)
        self.result_indices_table.setColumnWidth(1, 82)
        self.result_indices_table.setMaximumHeight(150)
        assay_layout.addWidget(self.result_indices_table)
        assay_layout.addWidget(QLabel("⌄  Metadados extraídos"))
        self.result_fields = QTableWidget(0, 2); self.result_fields.setHorizontalHeaderLabels([self._t("field"), self._t("value")])
        self.result_fields.setObjectName("studioMetadataResults")
        self.result_fields.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.result_fields.verticalHeader().hide()
        self.result_fields.verticalHeader().setDefaultSectionSize(26)
        self.result_fields.horizontalHeader().setFixedHeight(28)
        self.result_fields.setMaximumHeight(180)
        self.result_fields.setColumnWidth(0, 150)
        self.result_fields.horizontalHeader().setStretchLastSection(True); assay_layout.addWidget(self.result_fields, 1)
        self.result_destination = QLabel(); self.result_destination.setWordWrap(True); self.result_destination.setObjectName("studioResultDestination"); assay_layout.addWidget(self.result_destination)
        self.result_indices = QLabel(); self.result_indices.setVisible(False)
        properties = QWidget(); properties_layout = QVBoxLayout(properties)
        properties_layout.addWidget(QLabel(self._t("name"))); properties_layout.addWidget(self.pattern_key)
        properties_layout.addWidget(QLabel("Índices e destino da pasta selecionada"))
        properties_layout.addWidget(self.destination_label); properties_layout.addStretch(1)
        self.result_tabs.addTab(assay, "▣  Ensaio (Visualização)")
        self.result_tabs.addTab(properties, "ⓘ  Propriedades")
        right_layout.addWidget(self.result_tabs)
        columns.addWidget(right)
        columns.setStretchFactor(0, 2)
        columns.setStretchFactor(1, 5)
        columns.setStretchFactor(2, 4)
        columns.setSizes([280, 560, 480])

        footer = QFrame(); footer.setObjectName("studioFooter")
        bottom = QHBoxLayout(footer); bottom.setContentsMargins(8, 4, 8, 4)
        self.status = QLabel("●  Pronto     │     " + self._t("organization")); self.status.setWordWrap(True); bottom.addWidget(self.status, 1)
        self.save_button = QPushButton(self._t("save")); IconProvider.apply(self.save_button, "save")
        self.save_button.setObjectName("studioSaveButton")
        self.validate_button = QPushButton(self._t("validate")); IconProvider.apply(self.validate_button, "certificate")
        self.validate_button.setObjectName("studioValidateButton")
        self.publish_button = QPushButton(self._t("publish_action")); IconProvider.apply(self.publish_button, "cloud_sync")
        self.publish_button.setObjectName("studioPublishButton")
        self.publish_button.setEnabled(False)
        root.addWidget(footer)
        self.organization.currentIndexChanged.connect(self._organization_changed)
        self.tree.left_item_clicked.connect(self._tree_item_clicked)
        self.new_draft_button.clicked.connect(self._create_draft)
        self.search.textChanged.connect(self._filter_tree)
        self.configure_indexes_button.clicked.connect(self._configure_folder_binding)
        self.definition.textChanged.connect(self._refresh_preview)
        self.definition.textChanged.connect(self._invalidate_validation)
        self.pattern_key.textChanged.connect(self._invalidate_validation)
        self.save_button.clicked.connect(self._save_draft)
        self.validate_button.clicked.connect(self._validate)
        self.publish_button.clicked.connect(self._publish)
        self.run_test_button.clicked.connect(self._run_test)

    def _build_published_tab(self):
        layout = QVBoxLayout(self.published_tab)
        toolbar = QHBoxLayout(); self.refresh_published_button = QPushButton(self._t("refresh"))
        self.deactivate_button = QPushButton(self._t("deactivate"))
        toolbar.addWidget(self.refresh_published_button); toolbar.addWidget(self.deactivate_button); toolbar.addStretch()
        layout.addLayout(toolbar)
        self.published_table = QTableWidget(0, 5)
        self.published_table.setHorizontalHeaderLabels([self._t("pattern"), self._t("version"), self._t("status"), self._t("hash"), self._t("published_at")])
        self.published_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.published_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.published_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.published_table)
        self.published_status = QLabel(""); layout.addWidget(self.published_status)
        self.refresh_published_button.clicked.connect(self._refresh_published)
        self.deactivate_button.clicked.connect(self._deactivate_selected)

    def _build_history_tab(self):
        layout = QVBoxLayout(self.history_tab)
        versions_title = QLabel(self._t("history")); versions_title.setObjectName("studioPanelTitle")
        layout.addWidget(versions_title)
        self.history_table = QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels([self._t("pattern"), self._t("version"), self._t("status"), self._t("hash"), self._t("published_at")])
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.history_table)
        audit_title = QLabel(self._t("audit_section")); audit_title.setObjectName("studioPanelTitle")
        layout.addWidget(audit_title)
        self.audit_table = QTableWidget(0, 4)
        self.audit_table.setHorizontalHeaderLabels([self._t("date"), self._t("audit_action"), self._t("user"), self._t("pattern")])
        self.audit_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.audit_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.audit_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.audit_table)
        self.history_status = QLabel(""); layout.addWidget(self.history_status)

    def _load_organizations(self):
        self.organization.blockSignals(True)
        self.organization.clear()
        for item in self.organizations:
            self.organization.addItem(item.name, item.id)
        self.organization.blockSignals(False)
        self.organization.setCurrentIndex(0)
        self._organization_changed(0)

    def _organization_changed(self, _index):
        organization_id = self.organization.currentData()
        if organization_id is None:
            return
        self.organization_id = organization_id
        can_create_folder = self.context is None or self.context.has_permission("folder.create")
        self.new_subfolder_button.setVisible(can_create_folder)
        self._invalidate_validation()
        self.draft_id = self.draft_revision = None
        self._new_draft()
        self.editor_file_tab.setText("◇  untitled.jsonc")
        self._populate_tree()
        self._refresh_published()
        self._refresh_history()

    def _populate_tree(self):
        self.tree.clear(); self.folder_names.clear()
        org_item = QTreeWidgetItem([self.organization.currentText()]); org_item.setExpanded(True)
        self.tree.addTopLevelItem(org_item)
        folders_root = QTreeWidgetItem([self._t("folders")]); folders_root.setIcon(0, IconProvider.icon("folder")); folders_root.setExpanded(True)
        org_item.addChild(folders_root)
        folders = self.document_service.folder_service.list_folders(self.organization_id)
        by_parent = {}
        for folder in folders:
            by_parent.setdefault(folder.parent_id, []).append(folder)
            self.folder_names[folder.id] = folder.name
        def add_children(parent_item, parent_id, ancestors=()):
            if parent_id in ancestors:
                return
            for folder in sorted(by_parent.get(parent_id, []), key=lambda item: item.name.casefold()):
                binding = self.bindings.get(str(folder.id), EMPTY_BINDING)
                suffix = "  ·  Destino" if binding.get("destination") else (
                    "  ·  Índices" if binding.get("indexes") else "")
                node = QTreeWidgetItem([folder.name + suffix]); node.setIcon(0, IconProvider.icon("folder"))
                node.setData(0, self.FOLDER_ROLE, folder.id); parent_item.addChild(node)
                add_children(node, folder.id, ancestors + (parent_id,))
        add_children(folders_root, None)
        drafts_root = QTreeWidgetItem([self._t("draft_list")]); drafts_root.setIcon(0, IconProvider.icon("edit")); drafts_root.setExpanded(True)
        org_item.addChild(drafts_root)
        drafts = self.pattern_service.list_drafts(self.organization_id)
        for draft in drafts:
            node = QTreeWidgetItem([f"{draft['name']}  ·  r{draft['revision']}"])
            node.setData(0, self.DRAFT_ROLE, draft["id"]); drafts_root.addChild(node)
            if draft["id"] == self.draft_id:
                self.tree.setCurrentItem(node)
        self.tree.expandAll()

    def _filter_tree(self, text):
        query = text.strip().casefold()
        def visit(item):
            child_visible = False
            for index in range(item.childCount()):
                child_visible = visit(item.child(index)) or child_visible
            visible = not query or query in item.text(0).casefold() or child_visible
            item.setHidden(not visible)
            return visible
        for index in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(index))

    def _tree_item_clicked(self, item, _column):
        folder_id = item.data(0, self.FOLDER_ROLE)
        draft_id = item.data(0, self.DRAFT_ROLE)
        if folder_id is not None:
            self._bind_folder(int(folder_id))
        elif draft_id is not None:
            self._load_draft(int(draft_id))

    def _create_subfolder(self):
        parent_id = self.selected_folder_id
        name, accepted = QInputDialog.getText(
            self, self._t("new_subfolder"), self._t("folder_name"),
        )
        if not accepted:
            return
        try:
            folder = self.document_service.folder_service.create(
                self.organization_id, name, parent_id,
            )
            self.document_service.audit.record(
                "FOLDER_CREATED", organization_id=self.organization_id,
                target_type="folder", target_id=folder.id,
                description=f"Subpasta criada pelo Studio: {folder.name}",
                details={"folder_name": folder.name, "parent_id": parent_id},
            )
            self._populate_tree()
            stack = [self.tree.topLevelItem(index)
                     for index in range(self.tree.topLevelItemCount())]
            found = None
            while stack and found is None:
                current = stack.pop()
                if current.data(0, self.FOLDER_ROLE) == folder.id:
                    found = current
                else:
                    stack.extend(current.child(index) for index in range(current.childCount()))
            if found is not None:
                self.tree.setCurrentItem(found)
                self._bind_folder(folder.id)
        except Exception as exc:
            self._set_status(str(exc), error=True)

    def _bind_folder(self, folder_id):
        self.selected_folder_id = folder_id
        self.configure_indexes_button.setEnabled(True)
        binding = self.bindings.get(str(folder_id), EMPTY_BINDING)
        role = "destino" if binding.get("destination") else (
            "índices próprios" if binding.get("indexes") else "sem vínculo")
        self.destination_label.setText(
            f"Pasta selecionada: {self.folder_names[folder_id]} (ID: {folder_id}) · {role}")
        self.status.setText(self.destination_label.text())

    def _configure_folder_binding(self):
        if self.selected_folder_id is None:
            return
        try:
            dialog = BindingDialog(
                self.bindings.get(str(self.selected_folder_id), EMPTY_BINDING), self)
            if not dialog.exec():
                return
            self.bindings[str(self.selected_folder_id)] = dialog.binding
            self._populate_tree()
            self._invalidate_validation()
            self._bind_folder(self.selected_folder_id)
        except Exception as exc:
            self._set_status(str(exc), error=True)

    def _new_draft(self):
        self.draft_id = self.draft_revision = None
        self._invalidate_validation()
        self.bindings = {}
        self.selected_folder_id = None
        self.configure_indexes_button.setEnabled(False)
        self.pattern_key.clear()
        self.definition.setPlainText(json.dumps({
            "name": "Novo padrão", "version": 1, "separator": "_",
            "fields": [{"name": "codigo", "type": "string"}],
            "classification": ["codigo"], "validation": [],
        }, ensure_ascii=False, indent=2))
        self.code.clear(); self.result_fields.setRowCount(0)
        if hasattr(self, "result_indices_table"):
            self.result_indices_table.setRowCount(0)
        self.destination_label.setText(self._t("unbound")); self.test_result.setText(self._t("choose_draft"))
        self.result_destination.clear(); self.result_indices.clear(); self.status.clear()

    def _create_draft(self):
        name, accepted = QInputDialog.getText(
            self, self._t("new"), self._t("draft_name_prompt"), text=self.pattern_key.text().strip())
        if not accepted:
            return
        name = name.strip()
        if not name:
            self._set_status("Informe um nome para o rascunho.", error=True)
            return
        self._new_draft()
        self.pattern_key.setText(name)
        try:
            result = self.pattern_service.save_draft(
                self.organization_id, name, self.definition.toPlainText(), self.bindings)
            self.draft_id, self.draft_revision = result["id"], result["revision"]
            self.editor_file_tab.setText(f"◇  {name}.jsonc")
            self._populate_tree()
            self._set_status(self._t("saved", revision=result["revision"]))
        except Exception as exc:
            self._set_status(str(exc), error=True)

    def _load_draft(self, draft_id):
        try:
            draft = self.pattern_service.get_draft(self.organization_id, draft_id)
            self.draft_id, self.draft_revision = draft["id"], draft["revision"]
            self.bindings = draft.get("bindings", {})
            self.selected_folder_id = None
            self.pattern_key.setText(draft["name"])
            self.editor_file_tab.setText(f"◇  {draft['name']}.jsonc")
            source = draft.get("pattern_source") or json.dumps(
                draft["definition"], ensure_ascii=False, indent=2)
            self.definition.setPlainText(self._format_compact_json(source))
            folder_id = draft["definition"].get("folder_id")
            if folder_id in self.folder_names:
                self.destination_label.setText(f"{self._t('destination')}: {self.folder_names[folder_id]} (ID: {folder_id})")
            else:
                destination_count = sum(bool(binding.get("destination"))
                                        for binding in self.bindings.values())
                self.destination_label.setText(
                    f"{destination_count} destino(s) configurado(s)" if destination_count
                    else self._t("unbound"))
            self.configure_indexes_button.setEnabled(False)
            self._populate_tree()
            self.status.clear()
        except Exception as exc:
            self._set_status(str(exc), error=True)

    @staticmethod
    def _format_compact_json(source):
        """Indent compact strict JSON while preserving authored JSONC source."""
        if "\n" in source or "\r" in source:
            return source
        try:
            value = json.loads(source)
        except (TypeError, ValueError):
            return source
        return json.dumps(value, ensure_ascii=False, indent=2)

    def _definition_from_editor(self):
        source = self.definition.toPlainText()
        if len(source) > MAX_JSON:
            raise ValueError(self._t("json_error", error=f"definição acima do limite de {MAX_JSON} caracteres"))
        try:
            value = loads_jsonc(source)
        except ValueError as exc:
            message = str(exc)
            if message.startswith("JSON inválido: "):
                message = message.removeprefix("JSON inválido: ")
            raise ValueError(self._t("json_error", error=message)) from exc
        if not isinstance(value, dict):
            raise ValueError(self._t("json_error", error="root must be an object"))
        return value

    def _refresh_preview(self):
        try:
            definition = self._definition_from_editor()
            fields = definition.get("fields", [])
            self.definition_preview.setRowCount(len(fields))
            for row, field in enumerate(fields):
                for column, value in enumerate((field.get("key", field.get("name", "")),
                                                field.get("label", field.get("name", "")),
                                                field.get("type", ""))):
                    self.definition_preview.setItem(row, column, QTableWidgetItem(str(value)))
            folder_id = definition.get("folder_id")
            if folder_id in self.folder_names:
                self.destination_label.setText(f"{self._t('destination')}: {self.folder_names[folder_id]} (ID: {folder_id})")
        except (ValueError, TypeError, AttributeError):
            self.definition_preview.setRowCount(0)

    def _save_draft(self):
        try:
            self._definition_from_editor()
            source = self.definition.toPlainText()
            result = self.pattern_service.save_draft(
                self.organization_id, self.pattern_key.text().strip(), source,
                self.bindings, draft_id=self.draft_id,
                expected_revision=self.draft_revision)
            self.draft_id, self.draft_revision = result["id"], result["revision"]
            self.editor_file_tab.setText(f"◇  {self.pattern_key.text().strip()}.jsonc")
            self._populate_tree(); self._set_status(self._t("saved", revision=result["revision"]))
        except Exception as exc:
            self._set_status(str(exc), error=True)

    def _validate(self):
        self._invalidate_validation()
        try:
            definition = self._definition_from_editor()
            result = self.pattern_service.validate_draft(
                self.organization_id, self.pattern_key.text().strip(), definition, self.bindings)
            self._validated_signature = self._current_signature(definition)
            self.editor_status.setText("JSONC válido · execução preparada a partir do objeto JSON validado")
            self.publish_button.setEnabled(True)
            if result.get("folder_id") is None:
                self._set_status(self._t("validated_destinations", count=result["destinations"]))
            else:
                self._set_status(self._t("validated", folder=result["folder_name"], folder_id=result["folder_id"]))
        except Exception as exc:
            self._set_status(str(exc), error=True)

    def _run_test(self):
        try:
            result = self.pattern_service.preview_draft(
                self.organization_id, self.pattern_key.text().strip(),
                self._definition_from_editor(), self.code.text().strip(), self.bindings)
            self.test_result.setText(self._t("success")); self.test_result.setProperty("validationState", "valid")
            classification_fields = set(self._definition_from_editor().get("classification", []))
            metadata = [field for field in result["fields"]
                        if field.get("key", field.get("name")) not in classification_fields]
            self.result_fields.setRowCount(len(metadata))
            self.result_fields.setMaximumHeight(44 + max(1, len(metadata)) * 30)
            for row, field in enumerate(metadata):
                self.result_fields.setItem(row, 0, QTableWidgetItem(field["label"]))
                self.result_fields.setItem(row, 1, QTableWidgetItem(str(field["value"])))
            destination = f"{self._t('destination')}: {result['folder_name']} (ID: {result['folder_id']})"
            if result.get("document_name"):
                destination += f"\nNome gerado ({result['naming_locale']}): {result['document_name']}"
            self.result_destination.setText(destination)
            origin_labels = {
                key: self.folder_names.get(int(origin), origin)
                if str(origin).isdigit() else origin
                for key, origin in result["index_origins"].items()
            }
            for key, origin in result["index_origins"].items():
                if str(origin).isdigit():
                    origin_labels[key] = ("Próprio" if int(origin) == self.selected_folder_id
                                          else f"Herdado · {self.folder_names.get(int(origin), origin)}")
            rendered = [f"{key}={value} · {origin_labels.get(key, '—')}"
                        for key, value in result["indices"].items()]
            self.result_indices_table.setRowCount(len(result["indices"]))
            self.result_indices_table.setMaximumHeight(42 + len(result["indices"]) * 26)
            self.result_fields.setMaximumHeight(42 + max(1, len(metadata)) * 26)
            for row, (key, value) in enumerate(result["indices"].items()):
                display = key.replace("_", " ").title()
                for column, text in enumerate((display, str(value), str(origin_labels.get(key, "—")))):
                    self.result_indices_table.setItem(row, column, QTableWidgetItem(text))
            self.result_indices.setText(f"{self._t('indices')}: {', '.join(rendered) or '—'}")
        except Exception as exc:
            self.test_result.setText(f"{self._t('invalid')}: {exc}"); self.test_result.setProperty("validationState", "invalid")
            self.result_fields.setRowCount(0); self.result_destination.clear(); self.result_indices.clear()
            self.result_indices_table.setRowCount(0)
        self.test_result.style().unpolish(self.test_result); self.test_result.style().polish(self.test_result)

    def _publish(self):
        try:
            definition = self.definition.toPlainText()
            parsed_definition = self._definition_from_editor()
            if self._validated_signature != self._current_signature(parsed_definition):
                raise ValueError(self._t("validate_before_publish"))
            confirmation = QMessageBox.question(
                self, self._t("title"), self._t("confirm_publish"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if confirmation != QMessageBox.StandardButton.Yes:
                return
            result = self.pattern_service.publish(
                self.organization_id, self.pattern_key.text().strip(), definition,
                bindings=self.bindings)
            self._invalidate_validation()
            self._set_status(self._t("published_ok", version=result["version"]))
            self._refresh_published(); self._refresh_history()
            self.tabs.setCurrentWidget(self.published_tab)
        except Exception as exc:
            self._invalidate_validation()
            self._set_status(str(exc), error=True)

    def _refresh_published(self):
        if self.organization_id is None:
            return
        try:
            records = self.pattern_service.history(self.organization_id)
            active = [item for item in records if item["status"] == "ACTIVE"]
            self._fill_pattern_table(self.published_table, active)
            self.published_status.setText("")
        except Exception as exc:
            self.published_status.setText(str(exc))

    def _refresh_history(self):
        if self.organization_id is None:
            return
        try:
            self._fill_pattern_table(self.history_table, self.pattern_service.history(self.organization_id))
            events = self.pattern_service.audit.list_for_organization(self.organization_id, limit=500)
            events = [event for event in events if event.action in {
                "DOCUMENT_PATTERN_PUBLISHED", "DOCUMENT_PATTERN_DEACTIVATED",
                "DOCUMENT_PATTERN_DRAFT_SAVED"}]
            self.audit_table.setRowCount(len(events))
            for row, event in enumerate(events):
                values = (event.created_at, event.action, event.actor_name or event.actor_username or "—",
                          f"{event.target_type or '—'} #{event.target_id or '—'}")
                for column, value in enumerate(values):
                    self.audit_table.setItem(row, column, QTableWidgetItem(str(value)))
            self.history_status.setText("")
        except Exception as exc:
            self.history_status.setText(str(exc))

    def _fill_pattern_table(self, table, records):
        table.setRowCount(len(records))
        status_labels = {"ACTIVE": self._t("active"), "INACTIVE": self._t("inactive")}
        for row, item in enumerate(records):
            values = (item["pattern_key"], str(item["version"]), status_labels.get(item["status"], item["status"]),
                      item["definition_sha256"], item["published_at"])
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item["id"])
                    cell.setData(Qt.ItemDataRole.UserRole + 1, item["pattern_key"])
                table.setItem(row, column, cell)

    def _deactivate_selected(self):
        row = self.published_table.currentRow()
        if row < 0:
            self.published_status.setText(self._t("choose_pattern")); return
        pattern_id = self.published_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        try:
            self.pattern_service.deactivate(self.organization_id, pattern_id)
            self._refresh_published(); self._refresh_history()
        except Exception as exc:
            self.published_status.setText(str(exc))

    def _set_status(self, message, error=False):
        self.status.setText(message)
        self.status.setProperty("validationState", "invalid" if error else "valid")
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)

    def _current_signature(self, definition):
        canonical = json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        bindings = json.dumps(self.bindings, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return self.organization_id, self.pattern_key.text().strip(), canonical, bindings

    def _invalidate_validation(self, *_):
        self._validated_signature = None
        if hasattr(self, "editor_status"):
            self.editor_status.setText("JSONC editável · valide para preparar a representação executável")
        if hasattr(self, "publish_button"):
            self.publish_button.setEnabled(False)


class _StudioTree(QTreeWidget):
    left_item_clicked = pyqtSignal(object, int)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.position().toPoint())
            if item is not None:
                self.left_item_clicked.emit(item, self.indexAt(event.position().toPoint()).column())
