from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QBoxLayout,
    QComboBox,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.document_model import DocumentModel
from app.ui.icon_provider import IconProvider
from app.views.widgets.document_details_widget import DocumentDetailsWidget


class DocumentView(QWidget):
    import_requested = pyqtSignal()
    pattern_import_requested = pyqtSignal()
    pattern_admin_requested = pyqtSignal()
    search_requested = pyqtSignal(str)
    filter_requested = pyqtSignal(str)
    refresh_requested = pyqtSignal()
    document_selected = pyqtSignal(int)
    open_requested = pyqtSignal(int)
    convert_requested = pyqtSignal(int)
    pdf_tools_requested = pyqtSignal(int)
    delete_requested = pyqtSignal(int)
    favorite_requested = pyqtSignal(int)
    organization_changed = pyqtSignal(int)
    create_organization_requested = pyqtSignal()
    edit_organization_requested = pyqtSignal()
    delete_organization_requested = pyqtSignal()
    folder_selected = pyqtSignal(object)
    create_folder_requested = pyqtSignal()
    rename_folder_requested = pyqtSignal()
    delete_folder_requested = pyqtSignal()
    scope_changed = pyqtSignal(str)
    scanner_requested = pyqtSignal()
    visualize_requested = pyqtSignal(int)
    sign_requested = pyqtSignal(int)
    cloud_provider_changed = pyqtSignal(str)
    add_cloud_account_requested = pyqtSignal()
    sync_now_requested = pyqtSignal()
    pause_sync_requested = pyqtSignal()
    resume_sync_requested = pyqtSignal()
    disconnect_cloud_requested = pyqtSignal()
    cloud_history_requested = pyqtSignal()
    cloud_login_requested = pyqtSignal(str)
    cloud_oauth_settings_requested = pyqtSignal()
    map_cloud_folder_requested = pyqtSignal()
    unmap_cloud_folder_requested = pyqtSignal()
    copy_requested = pyqtSignal(int)
    paste_requested = pyqtSignal()
    restore_requested = pyqtSignal(int)
    permanent_delete_requested = pyqtSignal(int)
    empty_trash_requested = pyqtSignal()
    recalculate_storage_requested = pyqtSignal()
    largest_files_requested = pyqtSignal()
    change_storage_plan_requested = pyqtSignal()
    rename_document_requested = pyqtSignal(int)
    smart_filters_changed = pyqtSignal(object)
    configure_transport_requested = pyqtSignal()
    document_requests_requested = pyqtSignal()
    audit_history_requested = pyqtSignal()
    document_export_requested = pyqtSignal(int)
    document_audit_requested = pyqtSignal(int)
    corporate_design_requested = pyqtSignal()
    remote_mount_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("documentsView")
        self._compact: bool | None = None
        self._context = None
        self._feature_set = None
        self._filters_available = True
        self._filters_expanded = True
        self._cloud_folder_mapping_enabled = False
        self._selected_cloud_mapping = None
        self._remote_mounts = []
        self._remote_nodes = {}
        self._responsive_rows: list[QBoxLayout] = []
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("documentsScrollArea")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        root.addWidget(self.scroll_area)

        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("documentsScrollContent")
        self.main_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.scroll_content)
        self.main_layout.setContentsMargins(8, 10, 8, 8)
        self.main_layout.setSpacing(8)
        self.scroll_area.setWidget(self.scroll_content)

        # Left column: header, controls, actions, table
        left = QWidget()
        left.setObjectName("documentsListPanel")
        self.list_panel = left
        left.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        workspace_header = QFrame()
        workspace_header.setObjectName("documentWorkspaceHeader")
        header_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, workspace_header)
        header_layout.setContentsMargins(12, 10, 12, 10)
        header_layout.setSpacing(12)

        organization_group = QWidget()
        organization_group.setObjectName("documentHeaderGroup")
        organization_layout = QVBoxLayout(organization_group)
        organization_layout.setContentsMargins(0, 0, 0, 0)
        organization_layout.setSpacing(4)
        organization_caption = QLabel("Organização")
        organization_caption.setObjectName("documentHeaderCaption")
        organization_layout.addWidget(organization_caption)
        organization_row = QHBoxLayout()
        organization_row.setSpacing(6)
        self.organization_combo = QComboBox()
        self.organization_combo.setObjectName("organizationSelector")
        self.organization_combo.setMinimumWidth(190)
        self.organization_combo.setMaximumWidth(310)
        self.organization_combo.currentIndexChanged.connect(self._emit_organization)
        organization_row.addWidget(self.organization_combo)
        self.profile_badge = QLabel("Perfil: Essencial")
        self.profile_badge.setObjectName("organizationProfileBadge")
        organization_row.addWidget(self.profile_badge)
        self.btn_new_organization = self._icon_button("Nova organização", "organization_add")
        self.btn_edit_organization = self._icon_button("Editar organização", "edit")
        self.btn_delete_organization = self._icon_button("Excluir organização", "action_trash")
        self.btn_new_organization.clicked.connect(self.create_organization_requested.emit)
        self.btn_edit_organization.clicked.connect(self.edit_organization_requested.emit)
        self.btn_delete_organization.clicked.connect(self.delete_organization_requested.emit)
        organization_row.addWidget(self.btn_new_organization)
        organization_row.addWidget(self.btn_edit_organization)
        organization_row.addWidget(self.btn_delete_organization)
        organization_layout.addLayout(organization_row)
        header_layout.addWidget(organization_group, 2)

        cloud_group = QWidget()
        cloud_group.setObjectName("documentHeaderGroup")
        cloud_layout = QVBoxLayout(cloud_group)
        cloud_layout.setContentsMargins(0, 0, 0, 0)
        cloud_layout.setSpacing(4)
        cloud_caption = QLabel("Camada de Nuvem")
        cloud_caption.setObjectName("documentHeaderCaption")
        cloud_layout.addWidget(cloud_caption)
        cloud_row = QHBoxLayout()
        cloud_row.setSpacing(6)
        self.cloud_combo = QComboBox()
        self.cloud_combo.addItem("Local", "LOCAL")
        self.cloud_combo.addItem("OneDrive", "ONEDRIVE")
        self.cloud_combo.addItem("Google Drive", "GOOGLE_DRIVE")
        self.cloud_combo.currentIndexChanged.connect(self._emit_cloud_provider)
        cloud_row.addWidget(self.cloud_combo)
        self.btn_add_cloud = QPushButton("Adicionar Conta")
        self.btn_add_cloud.setObjectName("cloudAccountButton")
        IconProvider.apply(self.btn_add_cloud, "cloud_add")
        self.btn_add_cloud.clicked.connect(self.add_cloud_account_requested.emit)
        cloud_account_menu=QMenu(self.btn_add_cloud)
        cloud_account_menu.addAction("Microsoft OneDrive",lambda:self.cloud_login_requested.emit("ONEDRIVE"))
        cloud_account_menu.addAction("Google Drive",lambda:self.cloud_login_requested.emit("GOOGLE_DRIVE"))
        self.btn_add_cloud.setMenu(cloud_account_menu)
        cloud_row.addWidget(self.btn_add_cloud)
        self.btn_configure_provider = QPushButton("Configurar provedor")
        self.btn_configure_provider.setObjectName("configureCloudProviderButton")
        IconProvider.apply(self.btn_configure_provider, "provider_settings")
        self.btn_configure_provider.clicked.connect(self.cloud_oauth_settings_requested.emit)
        self.btn_configure_provider.setVisible(False)
        cloud_row.addWidget(self.btn_configure_provider)
        self.cloud_status_label = QLabel("Armazenamento local")
        self.cloud_status_label.setObjectName("cloudStatusLabel")
        cloud_row.addWidget(self.cloud_status_label)
        cloud_layout.addLayout(cloud_row)
        self.cloud_quota_label = QLabel("Nuvem: conecte uma conta para consultar a capacidade")
        self.cloud_quota_label.setObjectName("cloudStorageQuotaLabel")
        self.cloud_quota_label.setWordWrap(True)
        self.cloud_quota_progress = QProgressBar()
        self.cloud_quota_progress.setObjectName("cloudStorageQuotaProgress")
        self.cloud_quota_progress.setRange(0, 100)
        self.cloud_quota_progress.setTextVisible(True)
        self.cloud_quota_progress.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.cloud_quota_progress.hide()
        header_layout.addWidget(cloud_group, 2)

        # Estes widgets mantêm os contratos públicos de armazenamento, mas
        # sua composição visual pertence à lateral, abaixo da árvore.
        self.storage_label = QLabel("Carregando capacidade local…")
        self.storage_label.setObjectName("storageUsageLabel")
        self.storage_label.setWordWrap(True)
        self.storage_progress = QProgressBar()
        self.storage_progress.setObjectName("storageUsageProgress")
        self.storage_progress.setRange(0, 100)
        self.storage_progress.setTextVisible(True)
        self.storage_progress.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.btn_manage_storage = QPushButton("Gerenciar armazenamento")
        self.btn_manage_storage.setObjectName("manageStorageButton")
        IconProvider.apply(self.btn_manage_storage, "folder")
        storage_menu = QMenu(self.btn_manage_storage)
        storage_menu.addAction("Abrir lixeira", lambda: self._select_scope("trash"))
        storage_menu.addAction("Recalcular uso", self.recalculate_storage_requested.emit)
        storage_menu.addAction("Ver arquivos maiores", self.largest_files_requested.emit)
        storage_menu.addAction("Alterar plano", self.change_storage_plan_requested.emit)
        storage_menu.addAction("Sincronizar agora", self.sync_now_requested.emit)
        storage_menu.addAction("Ver erros da nuvem", self.cloud_history_requested.emit)
        self.btn_manage_storage.setMenu(storage_menu)
        left_layout.addWidget(workspace_header)
        self.workspace_header = workspace_header
        self._responsive_rows.extend((
            header_layout, organization_row, cloud_row,
        ))

        toolbar = QFrame()
        toolbar.setObjectName("documentActionBar")
        actions = QHBoxLayout(toolbar)
        actions.setContentsMargins(10, 6, 10, 6)
        actions.setSpacing(4)
        self.document_toolbar_buttons = []
        self.action_buttons = {}
        action_specs = (
            ("Novo", "new", self.create_folder_requested.emit),
            ("Importar", "import", self.import_requested.emit),
            ("Por código", "viewer_search", self.pattern_import_requested.emit),
            ("Studio", "provider_settings", self.pattern_admin_requested.emit),
            ("Abrir", "viewer_open", lambda: self._emit_for_selected(self.open_requested)),
            ("Scanner", "scanner", self.scanner_requested.emit),
            ("Visualizar", "visualize", lambda: self._emit_for_selected(self.visualize_requested)),
            ("PDF Tools", "pdf", lambda: self._emit_for_selected(self.pdf_tools_requested)),
            ("Converter", "converter", lambda: self._emit_for_selected(self.convert_requested)),
            ("Assinar", "sign", lambda: self._emit_for_selected(self.sign_requested)),
            ("Favorito", "action_star", lambda: self._emit_for_selected(self.favorite_requested)),
            ("Excluir", "action_trash", lambda: self._emit_for_selected(self.delete_requested)),
            ("Mais", "more", lambda: None),
            ("Sincronizar", "cloud_sync", lambda: None),
        )
        primary_toolbar_actions = {"Novo", "Importar", "Abrir", "Favorito", "Excluir", "Mais", "Sincronizar"}
        for text, icon, callback in action_specs:
            widget = self._icon_button(text, icon)
            widget.setProperty("actionText", text)
            widget.setProperty("primaryAction", text == "Novo")
            widget.setText(text)
            widget.setMinimumSize(68, 42)
            widget.setMaximumSize(16777215, 42)
            widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            widget.clicked.connect(callback)
            if text == "Sincronizar":
                actions.addStretch(1)
            if text in primary_toolbar_actions:
                actions.addWidget(widget)
                self.document_toolbar_buttons.append(widget)
            else:
                widget.hide()
            self.action_buttons[text] = widget
            if text == "Importar":
                self.btn_import = widget
            if text == "Sincronizar":
                self.btn_sync = widget
            if text == "Mais":
                self.btn_more = widget
        self.action_buttons["Studio"].setToolTip(
            "SmartFile Studio — publicar e administrar padrões documentais"
        )
        self.action_buttons["Studio"].setVisible(False)
        self.more_menu = QMenu(self.btn_more)
        self.more_copy_action = self.more_menu.addAction(
            IconProvider.icon("copy"), "Copiar",
            lambda: self._emit_for_selected(self.copy_requested),
        )
        self.more_paste_action = self.more_menu.addAction(
            IconProvider.icon("paste"), "Colar", self.paste_requested.emit,
        )
        self.more_rename_action = self.more_menu.addAction(
            IconProvider.icon("edit"), "Renomear",
            lambda: self._emit_for_selected(self.rename_document_requested),
        )
        self.more_trash_action = self.more_menu.addAction(
            IconProvider.icon("action_trash"), "Mover para lixeira",
            lambda: self._emit_for_selected(self.delete_requested),
        )
        self.more_pattern_action = self.more_menu.addAction(IconProvider.icon("viewer_search"), "Adicionar por código…", self.pattern_import_requested.emit)
        self.more_studio_action = self.more_menu.addAction(IconProvider.icon("provider_settings"), "SmartFile Studio…", self.pattern_admin_requested.emit)
        self.more_menu.addSeparator()
        self.more_tools_actions = [
            self.more_menu.addAction(IconProvider.icon("scanner"), "Captura e PDF", self.scanner_requested.emit),
            self.more_menu.addAction(IconProvider.icon("visualize"), "Visualizar documento", lambda: self._emit_for_selected(self.visualize_requested)),
            self.more_menu.addAction(IconProvider.icon("pdf"), "Ferramentas de PDF", lambda: self._emit_for_selected(self.pdf_tools_requested)),
            self.more_menu.addAction(IconProvider.icon("converter"), "Converter", lambda: self._emit_for_selected(self.convert_requested)),
            self.more_menu.addAction(IconProvider.icon("sign"), "Assinar", lambda: self._emit_for_selected(self.sign_requested)),
        ]
        self.more_copy_action.setShortcut(QKeySequence.StandardKey.Copy)
        self.more_paste_action.setShortcut(QKeySequence.StandardKey.Paste)
        self.more_rename_action.setShortcut(QKeySequence(Qt.Key.Key_F2))
        self.more_trash_action.setShortcut(QKeySequence(Qt.Key.Key_Delete))
        for action in (
            self.more_copy_action,
            self.more_paste_action,
            self.more_rename_action,
            self.more_trash_action,
        ):
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        self.more_menu.addSeparator()
        self.cloud_folder_menu = self.more_menu.addMenu("Pasta da nuvem")
        self.cloud_folder_menu.setIcon(IconProvider.icon("cloud_add"))
        self.cloud_folder_info_action = self.cloud_folder_menu.addAction(
            "Nenhuma pasta mapeada"
        )
        self.cloud_folder_info_action.setEnabled(False)
        self.map_cloud_folder_action = self.cloud_folder_menu.addAction(
            IconProvider.icon("folder"), "Mapear pasta da nuvem…",
            self.map_cloud_folder_requested.emit,
        )
        self.unmap_cloud_folder_action = self.cloud_folder_menu.addAction(
            IconProvider.icon("action_trash"), "Remover mapeamento",
            self.unmap_cloud_folder_requested.emit,
        )
        self.more_menu.addSeparator()
        self.enterprise_menu = self.more_menu.addMenu("Recursos empresariais")
        self.enterprise_menu.setIcon(IconProvider.icon("business"))
        self.transport_action = self.enterprise_menu.addAction(
            IconProvider.icon("provider_settings"), "Configurar transporte",
            self.configure_transport_requested.emit,
        )
        self.requests_action = self.enterprise_menu.addAction(
            IconProvider.icon("documents"), "Solicitações e prazos",
            self.document_requests_requested.emit,
        )
        self.audit_action = self.enterprise_menu.addAction(
            IconProvider.icon("history"), "Histórico auditável",
            self.audit_history_requested.emit,
        )
        self.design_action = self.enterprise_menu.addAction('Modo Design Corporativo…',self.corporate_design_requested.emit)
        self.more_document_audit = self.more_menu.addAction('Documento → Histórico/Auditoria',lambda:self.document_audit_requested.emit(self.selected_document_id()))
        self.more_menu.aboutToShow.connect(self._update_more_menu)
        self.btn_more.setMenu(self.more_menu)
        self.btn_more.setToolTip("Mais ações — clique para abrir o menu contextual")
        sync_menu = QMenu(self.btn_sync)
        sync_menu.addAction("Sincronizar Agora", self.sync_now_requested.emit)
        sync_menu.addAction("Pausar", self.pause_sync_requested.emit)
        sync_menu.addAction("Retomar", self.resume_sync_requested.emit)
        sync_menu.addSeparator()
        sync_menu.addAction("Conectar conta", self.add_cloud_account_requested.emit)
        sync_menu.addAction("Remover conta/login", self.disconnect_cloud_requested.emit)
        sync_menu.addAction("Histórico", self.cloud_history_requested.emit)
        sync_menu.addSeparator()
        self.oauth_settings_action = sync_menu.addAction(
            "Configurar provedor", self.cloud_oauth_settings_requested.emit
        )
        self.oauth_settings_action.setVisible(False)
        self.btn_sync.setMenu(sync_menu)
        left_layout.addWidget(toolbar)
        self.action_bar = toolbar

        filters_frame = QFrame()
        filters_frame.setObjectName("documentFilterBar")
        filters_layout = QVBoxLayout(filters_frame)
        filters_layout.setContentsMargins(10, 8, 10, 8)
        filters_layout.setSpacing(6)
        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("documentSearch")
        self.search_edit.setPlaceholderText("Pesquisar por nome, categoria ou tags")
        self.search_edit.textChanged.connect(self._emit_search)
        search_row.addWidget(self.search_edit, 1)
        type_label = QLabel("Tipo")
        type_label.setObjectName("documentFilterCaption")
        search_row.addWidget(type_label)
        self.type_combo = QComboBox()
        self.type_combo.addItems(["Todos", "PDF", "DOCX", "SPREADSHEET", "IMAGE", "TEXT", "OTHER"])
        self.type_combo.currentTextChanged.connect(self._emit_filter)
        self.type_combo.setFixedWidth(132)
        search_row.addWidget(self.type_combo)
        self.btn_advanced_filters = QPushButton("Filtros avançados")
        self.btn_advanced_filters.setObjectName("documentAdvancedFilters")
        IconProvider.apply(self.btn_advanced_filters, "more")
        self.btn_advanced_filters.setCheckable(True)
        self.btn_advanced_filters.setChecked(True)
        self.btn_advanced_filters.toggled.connect(self._toggle_smart_filters)
        search_row.addWidget(self.btn_advanced_filters)
        filters_layout.addLayout(search_row)
        self._responsive_rows.append(search_row)
        self.smart_filters_widget = QWidget()
        self.smart_filters_widget.setObjectName("documentSmartFilters")
        smart_filters = QHBoxLayout(self.smart_filters_widget)
        smart_filters.setContentsMargins(0, 0, 0, 0)
        source_label = QLabel("Origem")
        source_label.setObjectName("documentFilterCaption")
        smart_filters.addWidget(source_label)
        self.source_combo = QComboBox()
        self.source_combo.addItem("Todas", None)
        for label, value in (
            ("Importação", "IMPORT"), ("Scanner", "SCANNER"),
            ("Conversor", "CONVERTER"), ("Nuvem", "CLOUD_DOWNLOAD"),
            ("Assinatura", "DIGITAL_SIGNATURE"),
        ):
            self.source_combo.addItem(label, value)
        self.source_combo.currentIndexChanged.connect(self._emit_smart_filters)
        smart_filters.addWidget(self.source_combo)
        period_label = QLabel("Período")
        period_label.setObjectName("documentFilterCaption")
        smart_filters.addWidget(period_label)
        self.period_combo = QComboBox()
        self.period_combo.addItem("Todos", None)
        self.period_combo.addItem("Últimos 7 dias", 7)
        self.period_combo.addItem("Últimos 30 dias", 30)
        self.period_combo.addItem("Últimos 90 dias", 90)
        self.period_combo.currentIndexChanged.connect(self._emit_smart_filters)
        smart_filters.addWidget(self.period_combo)
        favorite_label = QLabel("Favorito")
        favorite_label.setObjectName("documentFilterCaption")
        smart_filters.addWidget(favorite_label)
        self.favorite_combo = QComboBox()
        self.favorite_combo.addItem("Todos", None)
        self.favorite_combo.addItem("Somente favoritos", True)
        self.favorite_combo.addItem("Sem favorito", False)
        self.favorite_combo.currentIndexChanged.connect(self._emit_smart_filters)
        smart_filters.addWidget(self.favorite_combo)
        smart_filters.addStretch(1)
        filters_layout.addWidget(self.smart_filters_widget)
        left_layout.addWidget(filters_frame)
        self.filters_frame = filters_frame
        self._responsive_rows.append(smart_filters)

        self.documents_table = QTableWidget(0, 7)
        self.documents_table.setHorizontalHeaderLabels([
            "Nome", "Tipo", "Categoria", "Tamanho", "Favorito", "Nuvem", "Modificado em",
        ])
        self.documents_table.setAlternatingRowColors(True)
        self.documents_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.documents_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.documents_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.documents_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.documents_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.documents_table.setMinimumHeight(280)
        self.documents_table.verticalHeader().setVisible(False)
        header = self.documents_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, self.documents_table.columnCount()):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.documents_table.itemSelectionChanged.connect(self._on_selection_changed)
        self.documents_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.documents_table.customContextMenuRequested.connect(self._show_document_context_menu)
        self._setup_document_shortcuts()

        browser_header = QFrame()
        browser_header.setObjectName("documentBrowserHeader")
        browser_header_layout = QHBoxLayout(browser_header)
        browser_header_layout.setContentsMargins(8, 4, 8, 4)
        browser_header_layout.setSpacing(5)
        self.breadcrumb_label = QLabel("Minha Organização")
        self.breadcrumb_label.setObjectName("documentBreadcrumb")
        self.breadcrumb_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        browser_header_layout.addWidget(self.breadcrumb_label, 1)
        self.btn_toggle_folders = self._icon_button("Mostrar ou ocultar navegação", "folder")
        self.btn_toggle_folders.setCheckable(True)
        self.btn_toggle_folders.setChecked(True)
        self.btn_toggle_details = self._icon_button("Mostrar ou ocultar detalhes", "documents")
        self.btn_toggle_details.setCheckable(True)
        self.btn_toggle_details.setChecked(True)
        self.btn_refresh = self._icon_button("Atualizar documentos", "cloud_sync")
        browser_header_layout.addWidget(self.btn_toggle_folders)
        browser_header_layout.addWidget(self.btn_toggle_details)
        browser_header_layout.addWidget(self.btn_refresh)
        left_layout.addWidget(browser_header)
        self.browser_header = browser_header

        browser = QSplitter(Qt.Orientation.Horizontal)
        browser.setObjectName("documentBrowserSplitter")
        folders_panel = QFrame()
        folders_panel.setObjectName("foldersPanel")
        folders_layout = QVBoxLayout(folders_panel)
        folders_layout.setContentsMargins(8, 8, 8, 8)
        folders_layout.setSpacing(3)
        navigation = (
            ("Documentos", "documents", "documents"),
            ("Favoritos", "action_star", "favorites"),
            ("Recentes", "recent", "recent"),
            ("Pastas", "folder", "folders"),
            ("Lixeira", "action_trash", "trash"),
        )
        self.scope_buttons = {}
        for text, icon, scope in navigation:
            nav_button = QPushButton(text)
            nav_button.setObjectName("documentNavigationButton")
            nav_button.setCheckable(True)
            IconProvider.apply(nav_button, icon)
            nav_button.clicked.connect(lambda _checked=False, value=scope: self._select_scope(value))
            folders_layout.addWidget(nav_button)
            self.scope_buttons[scope] = nav_button
        self.scope_buttons["documents"].setChecked(True)
        self.btn_empty_trash=QPushButton("Esvaziar lixeira"); IconProvider.apply(self.btn_empty_trash,"action_trash"); self.btn_empty_trash.clicked.connect(self.empty_trash_requested.emit); self.btn_empty_trash.hide(); folders_layout.addWidget(self.btn_empty_trash)
        folders_header = QHBoxLayout()
        folders_header.addWidget(QLabel("Pastas"))
        folders_header.addStretch()
        self.btn_new_folder = self._icon_button("Nova pasta", "folder_add")
        self.btn_rename_folder = self._icon_button("Renomear pasta", "edit")
        self.btn_delete_folder = self._icon_button("Excluir pasta", "action_trash")
        self.btn_remote_mount = self._icon_button("Montar acervo remoto", "cloud_add")
        self.btn_remote_mount.setObjectName("remoteMountButton")
        self.btn_remote_mount.setFixedSize(32, 32)
        self.btn_remote_mount.setToolTip(
            "Montar pasta existente como espelho lógico (não copia arquivos)"
        )
        self.btn_remote_mount.hide()
        self.btn_new_folder.clicked.connect(self.create_folder_requested.emit)
        self.btn_rename_folder.clicked.connect(self.rename_folder_requested.emit)
        self.btn_delete_folder.clicked.connect(self.delete_folder_requested.emit)
        self.btn_remote_mount.clicked.connect(self.remote_mount_requested.emit)
        folders_header.addWidget(self.btn_remote_mount)
        folders_header.addWidget(self.btn_new_folder)
        folders_header.addWidget(self.btn_rename_folder)
        folders_header.addWidget(self.btn_delete_folder)
        folders_layout.addLayout(folders_header)
        self.folder_tree = QTreeWidget()
        self.folder_tree.setHeaderHidden(True)
        self.folder_tree.setMinimumHeight(56)
        self.folder_tree.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored
        )
        self.folder_tree.currentItemChanged.connect(self._emit_folder)
        folders_layout.addWidget(self.folder_tree, 1)

        storage_sidebar_panel = QFrame()
        storage_sidebar_panel.setObjectName("storageSidebarPanel")
        storage_sidebar_layout = QVBoxLayout(storage_sidebar_panel)
        storage_sidebar_layout.setContentsMargins(7, 6, 7, 6)
        storage_sidebar_layout.setSpacing(3)
        storage_title = QLabel("Armazenamento")
        storage_title.setObjectName("storageSidebarTitle")
        storage_sidebar_layout.addWidget(storage_title)

        local_caption = QLabel("Local")
        local_caption.setObjectName("storageSidebarCaption")
        local_row = QHBoxLayout()
        local_row.setSpacing(5)
        local_row.addWidget(local_caption)
        local_row.addWidget(self.storage_label, 1)
        storage_sidebar_layout.addLayout(local_row)
        storage_sidebar_layout.addWidget(self.storage_progress)

        self.cloud_storage_caption = QLabel("Nuvem")
        self.cloud_storage_caption.setObjectName("storageSidebarCaption")
        cloud_storage_row = QHBoxLayout()
        cloud_storage_row.setSpacing(5)
        cloud_storage_row.addWidget(self.cloud_storage_caption)
        cloud_storage_row.addWidget(self.cloud_quota_label, 1)
        storage_sidebar_layout.addLayout(cloud_storage_row)
        storage_sidebar_layout.addWidget(self.cloud_quota_progress)
        storage_sidebar_layout.addWidget(self.btn_manage_storage)
        folders_layout.addWidget(storage_sidebar_panel, 0)

        self.storage_sidebar_panel = storage_sidebar_panel
        self.folders_layout = folders_layout
        browser.addWidget(folders_panel)
        browser.addWidget(self.documents_table)
        browser.setSizes([220, 720])
        browser.setCollapsible(0, True)
        left_layout.addWidget(browser, 1)
        self.browser_splitter = browser
        self.folders_panel = folders_panel

        self.details = DocumentDetailsWidget()
        self.details.open_requested.connect(self.open_requested.emit)
        self.details.convert_requested.connect(self.convert_requested.emit)
        self.details.pdf_tools_requested.connect(self.pdf_tools_requested.emit)
        self.details.trash_requested.connect(self.delete_requested.emit)
        self.details.favorite_requested.connect(self.favorite_requested.emit)
        self.btn_toggle_folders.toggled.connect(folders_panel.setVisible)
        self.btn_toggle_details.toggled.connect(self.details.setVisible)
        self.btn_refresh.clicked.connect(self.refresh_requested.emit)

        # Compatibilidade para consumidores que referenciam as ações públicas.
        self.btn_open = self.details.btn_open
        self.btn_convert = self.details.btn_convert
        self.btn_pdf = self.details.btn_pdf
        self.btn_delete = self.details.btn_trash
        self.btn_favorite = self.details.btn_favorite

        self.main_layout.addWidget(left, 3)
        self.main_layout.addWidget(self.details, 1)

        status_row = QHBoxLayout()
        status_row.setContentsMargins(4, 0, 4, 0)
        self.status_label = QLabel("Nenhum documento importado")
        self.status_label.setObjectName("documentCount")
        self.selection_status_label = QLabel("Nenhum item selecionado")
        self.selection_status_label.setObjectName("documentSelectionStatus")
        self.sync_status_label = QLabel("Sincronização pronta")
        self.sync_status_label.setObjectName("documentSyncStatus")
        status_row.addWidget(self.status_label)
        status_row.addStretch(1)
        status_row.addWidget(self.selection_status_label)
        status_row.addSpacing(18)
        status_row.addWidget(self.sync_status_label)
        left_layout.addLayout(status_row)
        self._set_document_actions_enabled(False)
        self._update_more_menu()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Mantém lista e detalhes lado a lado em notebooks comuns; o empilhamento
        # é reservado a janelas realmente estreitas.
        compact = event.size().width() < 1050
        self._apply_compact_layout(compact)
        # No Windows, o sizeHint dos controles pode sobreviver à mudança de
        # direção e criar rolagem horizontal invisível. No modo compacto a
        # largura acompanha cada resize do viewport; ao ampliar, os limites são
        # liberados novamente para não congelar o conteúdo.
        if compact:
            # Reserva a largura potencial da barra vertical: ela pode surgir
            # depois deste resize e reduzir o viewport no Windows/Qt em 14 px.
            vertical_bar_width = self.scroll_area.verticalScrollBar().sizeHint().width()
            viewport_width = max(
                0, self.scroll_area.viewport().width() - vertical_bar_width
            )
            self.scroll_content.setFixedWidth(viewport_width)
        else:
            self.scroll_content.setMinimumWidth(0)
            self.scroll_content.setMaximumWidth(16777215)

    def _apply_compact_layout(self, compact: bool) -> None:
        if compact == self._compact:
            return
        self._compact = compact
        self.main_layout.setDirection(
            QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        )
        row_direction = (
            QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        )
        for row in self._responsive_rows:
            row.setDirection(row_direction)
        if compact:
            # O backend Windows preserva minimumSizeHint dos layouts filhos
            # mesmo dentro de QScrollArea. Ignorar apenas a dica horizontal no
            # modo empilhado permite que a coluna acompanhe o viewport real.
            self.list_panel.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
            )
            self.details.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
            )
            self.details.setMinimumHeight(460)
            self.main_layout.setStretch(0, 0)
            self.main_layout.setStretch(1, 0)
        else:
            self.list_panel.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
            )
            self.details.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
            )
            self.details.setMinimumHeight(0)
            self.main_layout.setStretch(0, 3)
            self.main_layout.setStretch(1, 1)
        for button in self.document_toolbar_buttons:
            if compact:
                button.setText("")
                button.setFixedSize(38, 38)
            else:
                button.setText(str(button.property("actionText")))
                button.setMinimumSize(68, 42)
                button.setMaximumSize(16777215, 42)
        self.scroll_content.updateGeometry()

    def set_documents(self, documents: list[DocumentModel]):
        self.documents_table.setRowCount(len(documents))
        for row_index, document in enumerate(documents):
            name_item = QTableWidgetItem(document.name)
            name_item.setIcon(IconProvider.icon(self._document_icon(document)))
            self.documents_table.setItem(row_index, 0, name_item)
            self.documents_table.setItem(row_index, 1, QTableWidgetItem(document.file_type or ""))
            self.documents_table.setItem(row_index, 2, QTableWidgetItem(document.category or ""))
            self.documents_table.setItem(row_index, 3, QTableWidgetItem(self._format_size(document.size)))
            self.documents_table.setItem(row_index, 4, QTableWidgetItem("★" if document.favorite else ""))
            self.documents_table.setItem(row_index, 5, QTableWidgetItem(self._cloud_label(document)))
            self.documents_table.setItem(
                row_index, 6, QTableWidgetItem(self._format_datetime(document.updated_at)),
            )

            for column in range(self.documents_table.columnCount()):
                self.documents_table.item(row_index, column).setData(Qt.ItemDataRole.UserRole, document.id)

        self.documents_table.resizeRowsToContents()

    def set_organizations(self, organizations, active_id: int) -> None:
        self.organization_combo.blockSignals(True)
        self.organization_combo.clear()
        active_index = 0
        for index, organization in enumerate(organizations):
            self.organization_combo.addItem(organization.name, organization.id)
            if organization.id == active_id:
                active_index = index
        self.organization_combo.setCurrentIndex(active_index)
        self.organization_combo.blockSignals(False)
        if self.organization_combo.currentText():
            self.breadcrumb_label.setText(self.organization_combo.currentText())

    def set_folders(self, organization_name: str, folders) -> None:
        self.folder_tree.blockSignals(True)
        self.folder_tree.clear()
        root = QTreeWidgetItem([organization_name])
        root.setData(0, Qt.ItemDataRole.UserRole, None)
        root.setIcon(0, IconProvider.icon("organization"))
        self.folder_tree.addTopLevelItem(root)
        items = {}
        for folder in folders:
            item = QTreeWidgetItem([folder.name])
            item.setData(0, Qt.ItemDataRole.UserRole, folder.id)
            item.setIcon(0, IconProvider.icon("folder"))
            items[folder.id] = item
        for folder in folders:
            parent = items.get(folder.parent_id, root)
            parent.addChild(items[folder.id])
        root.setExpanded(True)
        self.folder_tree.setCurrentItem(root)
        self.folder_tree.expandAll()
        self.folder_tree.blockSignals(False)
        self._append_remote_tree()
        self.breadcrumb_label.setText(organization_name)
        self.folder_selected.emit(None)

    def set_cloud_settings(self, settings, account=None, oauth_state=None) -> None:
        self.cloud_combo.blockSignals(True)
        index = self.cloud_combo.findData(settings.sync_mode)
        self.cloud_combo.setCurrentIndex(max(0, index))
        self.cloud_combo.blockSignals(False)
        state = getattr(oauth_state, "value", oauth_state)
        if state == "NOT_CONFIGURED":
            text = "Integração não configurada pelo administrador"
        elif state == "AUTHENTICATING":
            text = "Autenticando…"
        elif state == "TOKEN_EXPIRED":
            text = "Autorização expirada — conecte novamente"
        elif state == "REAUTH_REQUIRED":
            text = "Nova autenticação necessária"
        elif state == "ERROR":
            text = "Erro na conexão da nuvem"
        elif state == "DISABLED":
            text = "Nuvem indisponível para este perfil"
        elif settings.sync_mode == "LOCAL":
            text = "Armazenamento local"
        elif settings.paused:
            text = f"{settings.sync_mode} — pausado"
        elif account:
            text = account.display_name or account.email or settings.sync_mode
        else:
            text = f"{settings.sync_mode} — conta necessária"
        if settings.last_sync:
            text += f" · última sincronização {settings.last_sync}"
        self.cloud_status_label.setText(text)
        self.sync_status_label.setText(text)

    def set_cloud_folder_mapping(self, mapping, enabled: bool) -> None:
        self._selected_cloud_mapping = mapping
        self._cloud_folder_mapping_enabled = bool(enabled)
        if mapping is None:
            self.cloud_folder_info_action.setText("Nenhuma pasta mapeada")
            self.map_cloud_folder_action.setText("Mapear pasta da nuvem…")
        else:
            self.cloud_folder_info_action.setText(
                f"OneDrive / {mapping.remote_name}"
            )
            self.map_cloud_folder_action.setText("Alterar mapeamento…")
        self._update_more_menu()

    def apply_cloud_permissions(self, context) -> None:
        self._context = context
        self.details.apply_permissions(context)
        can_view = context is None or context.has_permission("cloud.view")
        can_connect = context is None or context.has_permission("cloud.connect")
        can_sync = context is None or context.has_permission("cloud.sync")
        can_configure = (
            context is not None
            and context.has_permission("cloud.configure_provider")
        )
        self.cloud_combo.setVisible(can_view)
        self.cloud_status_label.setVisible(can_view)
        self.cloud_storage_caption.setVisible(can_view)
        self.cloud_quota_label.setVisible(can_view)
        self.cloud_quota_progress.setVisible(can_view and self.cloud_quota_progress.maximum() > 0)
        self.btn_add_cloud.setVisible(can_view and can_connect)
        self.btn_sync.setVisible(can_view and can_sync)
        self.oauth_settings_action.setVisible(can_configure)
        self.btn_configure_provider.setVisible(can_configure)
        can_import = context is None or context.has_permission("document.import")
        can_update = context is None or context.has_permission("document.update")
        can_folder = context is None or context.has_permission("folder.create")
        can_organization = context is None or context.has_permission("organization.update")
        self.btn_import.setEnabled(can_import)
        self.action_buttons["Por código"].setEnabled(can_import)
        self.more_pattern_action.setEnabled(can_import)
        organization_id = getattr(getattr(context, "active_organization", None), "id", None)
        member = next((item for item in getattr(context, "memberships", [])
                       if item.organization_id == organization_id and item.status == "ACTIVE"), None)
        can_publish_patterns = bool(context and (
            context.is_system_admin() or (member and member.role in {"OWNER", "ADMIN"})))
        self.action_buttons["Studio"].setVisible(can_publish_patterns)
        self.more_studio_action.setVisible(can_publish_patterns)
        self.action_buttons["Excluir"].setEnabled(context is None or context.has_permission("document.delete"))
        self.action_buttons["Novo"].setEnabled(context is None or context.has_permission("document.create"))
        self.action_buttons["Favorito"].setEnabled(can_update)
        can_tools = context is None or context.has_permission("tools.use")
        for action in self.more_tools_actions:
            action.setVisible(can_tools)
        self.more_tools_actions[1].setEnabled(can_update)
        self.more_tools_actions[2].setEnabled(can_update)
        self.more_tools_actions[3].setEnabled(can_update)
        self.more_tools_actions[4].setEnabled(can_update)
        for name in ("Scanner", "PDF Tools", "Converter", "Assinar"):
            self.action_buttons[name].setEnabled(can_tools)
        self.btn_new_folder.setEnabled(can_folder)
        self.btn_rename_folder.setEnabled(can_folder)
        self.btn_delete_folder.setEnabled(can_folder)
        self.btn_edit_organization.setEnabled(can_organization)
        self.btn_delete_organization.setEnabled(can_organization)
        self.transport_action.setEnabled(
            context is None or context.has_permission("transport.configure")
        )
        self.requests_action.setEnabled(
            context is None or context.has_permission("document.request.view")
        )
        self.audit_action.setEnabled(
            context is None or context.has_permission("audit.view")
        )
        self.design_action.setEnabled(can_organization)
        self._update_more_menu()

    def apply_profile_features(self, feature_set) -> None:
        self._feature_set = feature_set
        self.profile_badge.setText(f"Perfil: {feature_set.profile_name}")
        indexed = feature_set.has("indexed_filters")
        self._filters_available = indexed
        self.btn_advanced_filters.setVisible(indexed)
        self.smart_filters_widget.setVisible(indexed and self._filters_expanded)
        self.transport_action.setVisible(feature_set.has("server_transport"))
        self.requests_action.setVisible(feature_set.has("document_requests"))
        self.audit_action.setVisible(feature_set.has("audit_history"))
        self.enterprise_menu.menuAction().setVisible(
            feature_set.profile_code == "BUSINESS"
            and any((
                feature_set.has("server_transport"),
                feature_set.has("document_requests"),
                feature_set.has("audit_history"),
            ))
        )
        self.action_buttons["Assinar"].setVisible(feature_set.has("digital_signature"))
        self.btn_remote_mount.setVisible(feature_set.has("multicloud_workspace"))
        if not feature_set.has("cloud_sync"):
            self.cloud_combo.setCurrentIndex(0)
            self.cloud_combo.setEnabled(False)
            self.btn_add_cloud.setVisible(False)
            self.btn_sync.setVisible(False)
            self.cloud_storage_caption.setVisible(False)
            self.cloud_quota_label.setVisible(False)
            self.cloud_quota_progress.setVisible(False)
        else:
            self.cloud_combo.setEnabled(True)

    def set_storage_usage(self, summary) -> None:
        used = self._format_gb(summary.used_bytes)
        quota = self._format_gb(summary.quota_bytes)
        reserved = self._format_gb(summary.reserved_bytes)
        available = self._format_gb(summary.available_bytes)
        local_free = self._format_gb(summary.local_free_bytes)
        self.storage_label.setText(f"{used} de {quota} usados")
        details = (
            f"Plano: {summary.plan_name}\nReservado: {reserved}\n"
            f"Disponível: {available}\nDisco livre: {local_free}\nNível: {summary.level}"
        )
        self.storage_label.setToolTip(details)
        self.storage_label.setAccessibleDescription(details)
        self.storage_progress.setValue(round(summary.percent))
        self.storage_progress.setFormat(f"{summary.percent:.1f}% — {summary.level}")
        self.storage_progress.setAccessibleName(
            f"Uso do armazenamento {summary.percent:.1f} por cento, estado {summary.level}"
        )

    def set_physical_storage_usage(self,usage):
        details=self.storage_label.toolTip()+(
            f'\nFísico da organização — GED: {usage.ged_bytes:,} bytes'
            f'\nValidações históricas: {usage.validation_bytes:,} bytes'
            f'\nComprovantes: {usage.receipt_bytes:,} bytes'
            f'\nRecebidos na LAN: {usage.inbox_bytes:,} bytes'
            f'\nTotal físico gerenciado desta instalação (todas as organizações): {usage.installation_total_bytes:,} bytes'
            '\nInclui órfãos nos diretórios gerenciados; não inclui banco, logs, backups externos ou cache. A quota GED não mudou.')
        self.storage_label.setToolTip(details);self.storage_label.setAccessibleDescription(details)

    def set_cloud_quota_loading(self, provider: str) -> None:
        name = self._cloud_provider_name(provider)
        self.cloud_quota_label.setText(f"{name} — consultando capacidade…")
        self.cloud_quota_progress.setRange(0, 0)
        self.cloud_quota_progress.setVisible(True)

    def clear_cloud_quota(self) -> None:
        self.cloud_quota_label.setText(
            "Nuvem: conecte uma conta para consultar a capacidade"
        )
        self.cloud_quota_progress.setRange(0, 100)
        self.cloud_quota_progress.hide()

    def set_cloud_quota(self, quota) -> None:
        provider = self._cloud_provider_name(quota.provider)
        status = getattr(quota.status, "value", quota.status)
        snapshot = quota.used_bytes is not None
        if status == "AUTHENTICATION_REQUIRED":
            prefix = f"{provider} — autenticação necessária"
        elif status == "PERMISSION_DENIED":
            prefix = f"{provider} — sem permissão para consultar capacidade"
        elif status == "NOT_SUPPORTED":
            prefix = f"{provider} — capacidade não suportada"
        elif status == "TEMPORARILY_UNAVAILABLE":
            prefix = f"{provider} — capacidade temporariamente indisponível"
        else:
            prefix = provider

        if snapshot and quota.total_bytes is not None:
            details = (
                f"{self._format_gb(quota.used_bytes)} de "
                f"{self._format_gb(quota.total_bytes)}"
            )
            if quota.available_bytes is not None:
                details += f" · {self._format_gb(quota.available_bytes)} disponíveis"
        elif snapshot:
            details = f"{self._format_gb(quota.used_bytes)} utilizados · plano sem limite informado"
        else:
            details = ""
        if status == "TEMPORARILY_UNAVAILABLE" and snapshot:
            details = f"última informação conhecida: {details}"
        if quota.fetched_at is not None:
            details += f" · atualizado {quota.fetched_at.astimezone().strftime('%d/%m %H:%M')}"
        self.cloud_quota_label.setText(
            prefix + (f" · {details}" if details else "")
        )
        self.cloud_quota_label.setToolTip(quota.message or "")
        percent = quota.percent
        self.cloud_quota_progress.setRange(0, 100)
        if percent is None:
            self.cloud_quota_progress.hide()
        else:
            self.cloud_quota_progress.setValue(round(percent))
            self.cloud_quota_progress.setFormat(f"{percent:.1f}% remoto")
            self.cloud_quota_progress.setVisible(True)

    @staticmethod
    def _cloud_provider_name(provider: str) -> str:
        return {
            "ONEDRIVE": "OneDrive",
            "GOOGLE_DRIVE": "Google Drive",
        }.get(str(provider), str(provider))

    def selected_folder_id(self) -> int | None:
        item = self.folder_tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else None

    def _select_scope(self, scope: str) -> None:
        self._current_scope=scope
        for name, button in self.scope_buttons.items():
            button.setChecked(name == scope)
        self.folder_tree.setVisible(scope in {"documents", "folders"})
        self.btn_empty_trash.setVisible(scope=="trash")
        self._update_more_menu()
        self.scope_changed.emit(scope)

    def show_document_details(self, document: DocumentModel | None):
        self.details.set_document(document)

    def set_status(self, text: str):
        self.status_label.setText(text)

    def current_search(self) -> str:
        return self.search_edit.text().strip()

    def current_type_filter(self) -> str:
        return self.type_combo.currentText()

    def selected_document_id(self) -> int | None:
        selected = self.documents_table.selectionModel().selectedRows()
        if not selected:
            return None
        row = selected[0].row()
        item = self.documents_table.item(row, 0)
        if item is None:
            return None
        return int(item.data(Qt.ItemDataRole.UserRole) or 0) or None

    def _emit_search(self, text: str):
        self.search_requested.emit(text)

    def _on_selection_changed(self):
        document_id = self.selected_document_id()
        self._set_document_actions_enabled(document_id is not None)
        self._update_more_menu()
        self.selection_status_label.setText(
            "1 item selecionado" if document_id is not None else "Nenhum item selecionado"
        )
        if document_id is not None:
            self.document_selected.emit(document_id)

    def _toggle_smart_filters(self, expanded: bool) -> None:
        self._filters_expanded = bool(expanded)
        self.smart_filters_widget.setVisible(
            self._filters_available and self._filters_expanded
        )

    def _set_document_actions_enabled(self, enabled: bool):
        self.details.set_actions_enabled(enabled)

    def _emit_filter(self, value: str):
        self.filter_requested.emit(value)
        self._emit_smart_filters()

    def _emit_smart_filters(self, *_args) -> None:
        self.smart_filters_changed.emit({
            "file_type": self.type_combo.currentText(),
            "source_type": self.source_combo.currentData(),
            "period_days": self.period_combo.currentData(),
            "favorite": self.favorite_combo.currentData(),
        })

    def _emit_organization(self, index: int) -> None:
        organization_id = self.organization_combo.itemData(index)
        if organization_id is not None:
            self.organization_changed.emit(int(organization_id))

    def _emit_cloud_provider(self, index: int) -> None:
        provider = self.cloud_combo.itemData(index)
        if provider:
            self.cloud_provider_changed.emit(str(provider))

    def _emit_folder(self, current, _previous) -> None:
        self._update_breadcrumb(current)
        self._update_more_menu()
        value = current.data(0, Qt.ItemDataRole.UserRole) if current else None
        # Itens remotos são somente espelho: nunca são usados como folder_id do GED.
        self.folder_selected.emit(value if isinstance(value, int) else None)

    def set_remote_mounts(self, mounts, nodes_by_mount) -> None:
        self._remote_mounts=list(mounts);self._remote_nodes=dict(nodes_by_mount)
        self._append_remote_tree()

    def set_remote_inventory_status(self, status: str, message: str) -> None:
        self.btn_remote_mount.setProperty("inventoryStatus", status)
        self.btn_remote_mount.setToolTip(message or "Montar acervo remoto")
        self.btn_remote_mount.style().unpolish(self.btn_remote_mount)
        self.btn_remote_mount.style().polish(self.btn_remote_mount)

    def _append_remote_tree(self) -> None:
        for index in reversed(range(self.folder_tree.topLevelItemCount())):
            item=self.folder_tree.topLevelItem(index)
            if item.data(0,Qt.ItemDataRole.UserRole)=="REMOTE_INVENTORY_ROOT":
                self.folder_tree.takeTopLevelItem(index)
        if not self._remote_mounts or not (
            self._feature_set and self._feature_set.has("multicloud_workspace")
        ):return
        root=QTreeWidgetItem(["Acervo remoto"])
        root.setData(0,Qt.ItemDataRole.UserRole,"REMOTE_INVENTORY_ROOT")
        root.setIcon(0,IconProvider.icon("cloud_sync"));self.folder_tree.addTopLevelItem(root)
        for mount in self._remote_mounts:
            mount_item=QTreeWidgetItem([f"{mount.logical_mount_name}  ·  {mount.provider}"])
            mount_item.setData(0,Qt.ItemDataRole.UserRole,{"remote_mount_id":mount.id})
            mount_item.setIcon(0,IconProvider.icon("cloud_add"));root.addChild(mount_item)
            by_path={"":mount_item}
            for node in self._remote_nodes.get(mount.id,[]):
                if node.node_type!="FOLDER":continue
                parent_path=node.logical_path.rpartition("/")[0]
                item=QTreeWidgetItem([node.name])
                item.setData(0,Qt.ItemDataRole.UserRole,{"remote_node_id":node.id})
                item.setIcon(0,IconProvider.icon("folder"))
                by_path.get(parent_path,mount_item).addChild(item);by_path[node.logical_path]=item
        root.setExpanded(True)

    def _update_breadcrumb(self, item: QTreeWidgetItem | None) -> None:
        if item is None:
            self.breadcrumb_label.setText(self.organization_combo.currentText())
            return
        parts: list[str] = []
        current = item
        while current is not None:
            parts.append(current.text(0))
            current = current.parent()
        self.breadcrumb_label.setText("  ›  ".join(reversed(parts)))

    def _emit_for_selected(self, signal) -> None:
        document_id = self.selected_document_id()
        if document_id is not None:
            signal.emit(document_id)

    def _show_document_context_menu(self,position):
        menu=QMenu(self); document_id=self.selected_document_id(); trash=getattr(self,"_current_scope","documents")=="trash"
        can_update = self._context is None or self._context.has_permission("document.update")
        can_create = self._context is None or self._context.has_permission("document.create")
        if document_id is not None:
            menu.addAction("Exportar cópia…",lambda:self.document_export_requested.emit(document_id))
            menu.addAction("Histórico/Auditoria",lambda:self.document_audit_requested.emit(document_id))
            copy_action = menu.addAction(IconProvider.icon("copy"),"Copiar",lambda:self.copy_requested.emit(document_id))
            copy_action.setShortcut(QKeySequence.StandardKey.Copy)
            if trash:
                menu.addAction(IconProvider.icon("restore"),"Restaurar",lambda:self.restore_requested.emit(document_id)).setEnabled(can_update)
                delete_action = menu.addAction(IconProvider.icon("action_trash"),"Excluir definitivamente",lambda:self.permanent_delete_requested.emit(document_id))
                delete_action.setShortcut(QKeySequence(Qt.Key.Key_Delete))
                delete_action.setEnabled(can_update)
            else:
                rename_action = menu.addAction(IconProvider.icon("edit"),"Renomear",lambda:self.rename_document_requested.emit(document_id))
                rename_action.setShortcut(QKeySequence(Qt.Key.Key_F2))
                rename_action.setEnabled(can_update)
                delete_action = menu.addAction(IconProvider.icon("action_trash"),"Mover para lixeira",lambda:self.delete_requested.emit(document_id))
                delete_action.setShortcut(QKeySequence(Qt.Key.Key_Delete))
                delete_action.setEnabled(can_update)
        paste_action = menu.addAction(IconProvider.icon("paste"),"Colar",self.paste_requested.emit)
        paste_action.setShortcut(QKeySequence.StandardKey.Paste)
        paste_action.setEnabled(can_create)
        if trash: menu.addSeparator(); menu.addAction(IconProvider.icon("action_trash"),"Esvaziar lixeira",self.empty_trash_requested.emit).setEnabled(can_update)
        menu.exec(self.documents_table.viewport().mapToGlobal(position))

    def _setup_document_shortcuts(self) -> None:
        """Instala atalhos somente na tabela para não capturar edição em campos de texto."""
        bindings = (
            ("copy", QKeySequence.StandardKey.Copy, self._copy_selected),
            ("paste", QKeySequence.StandardKey.Paste, self._paste_from_keyboard),
            ("rename", QKeySequence(Qt.Key.Key_F2), self._rename_from_keyboard),
            ("delete", QKeySequence(Qt.Key.Key_Delete), self._delete_from_keyboard),
            ("context", QKeySequence("Shift+F10"), self._show_keyboard_context_menu),
            ("menu", QKeySequence(Qt.Key.Key_Menu), self._show_keyboard_context_menu),
        )
        self.document_shortcuts = {}
        for name, sequence, callback in bindings:
            shortcut = QShortcut(sequence, self.documents_table)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
            self.document_shortcuts[name] = shortcut

    def _copy_selected(self) -> None:
        self._emit_for_selected(self.copy_requested)

    def _paste_from_keyboard(self) -> None:
        if self._context is None or self._context.has_permission("document.create"):
            self.paste_requested.emit()

    def _rename_from_keyboard(self) -> None:
        can_update = self._context is None or self._context.has_permission("document.update")
        if can_update and getattr(self, "_current_scope", "documents") != "trash":
            self._emit_for_selected(self.rename_document_requested)

    def _delete_from_keyboard(self) -> None:
        document_id = self.selected_document_id()
        can_update = self._context is None or self._context.has_permission("document.update")
        if document_id is None or not can_update:
            return
        if getattr(self, "_current_scope", "documents") == "trash":
            self.permanent_delete_requested.emit(document_id)
        else:
            self.delete_requested.emit(document_id)

    def _show_keyboard_context_menu(self) -> None:
        index = self.documents_table.currentIndex()
        position = (
            self.documents_table.visualRect(index).center()
            if index.isValid()
            else self.documents_table.viewport().rect().center()
        )
        self._show_document_context_menu(position)

    def _update_more_menu(self) -> None:
        selected = self.selected_document_id() is not None
        can_update = self._context is None or self._context.has_permission("document.update")
        can_create = self._context is None or self._context.has_permission("document.create")
        trash = getattr(self, "_current_scope", "documents") == "trash"
        self.more_document_audit.setEnabled(selected)
        self.more_copy_action.setEnabled(selected)
        self.more_paste_action.setEnabled(can_create)
        self.more_rename_action.setEnabled(selected and can_update and not trash)
        self.more_trash_action.setEnabled(selected and can_update and not trash)
        logical_folder = (
            self.selected_folder_id() is not None
            and getattr(self, "_current_scope", "documents") in {"documents", "folders"}
        )
        available = self._cloud_folder_mapping_enabled and logical_folder
        self.cloud_folder_menu.menuAction().setVisible(
            self._cloud_folder_mapping_enabled or self._selected_cloud_mapping is not None
        )
        self.cloud_folder_info_action.setVisible(self._selected_cloud_mapping is not None)
        self.map_cloud_folder_action.setEnabled(available)
        self.unmap_cloud_folder_action.setVisible(self._selected_cloud_mapping is not None)
        self.unmap_cloud_folder_action.setEnabled(available)

    @staticmethod
    def _icon_button(text: str, icon: str) -> QPushButton:
        button = QPushButton()
        button.setObjectName("documentToolbarButton")
        button.setToolTip(text)
        button.setAccessibleName(text)
        button.setFixedSize(38, 38)
        IconProvider.apply(button, icon)
        return button

    def _emit_open(self):
        document_id = self.selected_document_id()
        if document_id is not None:
            self.open_requested.emit(document_id)

    def _emit_convert(self):
        document_id = self.selected_document_id()
        if document_id is not None:
            self.convert_requested.emit(document_id)

    def _emit_pdf_tools(self):
        document_id = self.selected_document_id()
        if document_id is not None:
            self.pdf_tools_requested.emit(document_id)

    def _emit_delete(self):
        document_id = self.selected_document_id()
        if document_id is not None:
            self.delete_requested.emit(document_id)

    def _emit_favorite(self):
        document_id = self.selected_document_id()
        if document_id is not None:
            self.favorite_requested.emit(document_id)

    def _format_size(self, size: int | None) -> str:
        if size is None:
            return ""
        units = ["B", "KB", "MB", "GB"]
        value = float(size)
        for unit in units:
            if value < 1024 or unit == units[-1]:
                return f"{value:.0f} {unit}"
            value /= 1024
        return f"{value:.0f} GB"

    @staticmethod
    def _document_icon(document: DocumentModel) -> str:
        file_type = (document.file_type or "").upper()
        if file_type == "PDF":
            return "pdf"
        if file_type in {"IMAGE", "JPG", "JPEG", "PNG", "TIFF"}:
            return "image"
        return "documents"

    @staticmethod
    def _format_datetime(value: str | None) -> str:
        if not value:
            return "—"
        try:
            return datetime.fromisoformat(value).astimezone().strftime("%d/%m/%Y %H:%M")
        except (TypeError, ValueError):
            return str(value).replace("T", " ")[:16]

    @staticmethod
    def _format_gb(size: int) -> str:
        value = max(0, int(size)) / (1024 ** 3)
        return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " GB"

    @staticmethod
    def _cloud_label(document: DocumentModel) -> str:
        labels = {
            "LOCAL_ONLY": "🖥 Local", "PENDING_UPLOAD": "⟳ Pendente",
            "UPLOADING": "⟳ Sincronizando", "SYNCED": f"☁ {document.cloud_provider or 'Nuvem'}",
            "PENDING_DOWNLOAD": "⟳ Baixando", "CONFLICT": "⚠ Conflito",
            "ERROR": "⚠ Erro", "SYNC_ERROR": "⚠ Erro", "REMOTE_DELETED": "⚠ Removido na nuvem",
            "LOCAL_DELETED": "🗑 Removido localmente",
        }
        return labels.get(document.cloud_status, document.cloud_status)
