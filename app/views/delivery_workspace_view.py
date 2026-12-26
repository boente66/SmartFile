from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt, QCoreApplication, QDate, QLocale, QSize, QTime, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDateTimeEdit, QFormLayout, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSplitter,
    QProgressBar, QStackedWidget, QTextEdit, QVBoxLayout, QWidget,
)

from app.ui.icon_provider import IconProvider
from app.views.widgets.flow_step_indicator import FlowStepIndicator
from app.models.request_stage import request_stage


def _tr(source: str) -> str:
    return QCoreApplication.translate("UI", source)


def _local_datetime(value: str | None, *, short: bool = False) -> str:
    if not value:
        return _tr("Sem prazo")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone()
        try:
            from app.i18n.translator import language_manager
            locale = QLocale(language_manager().language)
        except Exception:
            locale = QLocale()
        pt_br = locale.name().lower().replace("-", "_") == "pt_br"
        pattern = "dd/MM" if short and pt_br else locale.dateFormat(QLocale.FormatType.ShortFormat)
        if not short and pt_br:
            pattern = "dd/MM/yyyy"
        elif not short and "yyyy" not in pattern:
            pattern = pattern.replace("yy", "yyyy")
        date = locale.toString(QDate(parsed.year, parsed.month, parsed.day), pattern)
        if short:
            return date
        time = locale.toString(QTime(parsed.hour, parsed.minute), locale.timeFormat(QLocale.FormatType.ShortFormat))
        return _tr("{date} às {time}").format(date=date, time=time)
    except (TypeError, ValueError):
        return _tr("Data indisponível")


class WorkspacePanels(QStackedWidget):
    def addTab(self, widget, _label):
        return self.addWidget(widget)


class RequestListRow(QFrame):
    """Compact inbox row with identity, origin, document and localized status."""

    def __init__(self, request, display_name: str, department: str, unread: bool, parent=None):
        super().__init__(parent)
        self.setObjectName("requestInboxRow")
        self.setProperty("unread", "true" if unread else "false")
        root = QHBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(10)
        avatar = QLabel((display_name.strip()[:1] or "?").upper())
        avatar.setObjectName("requestAvatar")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setFixedSize(38, 38)
        root.addWidget(avatar, 0, Qt.AlignmentFlag.AlignVCenter)
        text = QVBoxLayout()
        text.setSpacing(2)
        heading = QLabel(" · ".join(value for value in (department, display_name) if value) or _tr("Solicitante indisponível"))
        heading.setObjectName("requestRowHeading")
        heading.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        document = QLabel(f"{_tr('Solicitou')}: {request.title}")
        document.setObjectName("requestRowDocument")
        document.setWordWrap(True)
        text.addWidget(heading)
        text.addWidget(document)
        root.addLayout(text, 1)
        when = QLabel(_local_datetime(getattr(request, "created_at", None), short=True))
        when.setObjectName("requestRowDate")
        root.addWidget(when, 0, Qt.AlignmentFlag.AlignVCenter)
        status_text = _tr("Nova solicitação") if unread else _tr(DeliveryWorkspaceView.STATUS_LABELS.get(request.status, "Situação indisponível"))
        status = QLabel(("● " if unread else "") + status_text)
        status.setObjectName("requestRowStatus")
        status.setProperty("newRequest", "true" if unread else "false")
        root.addWidget(status, 0, Qt.AlignmentFlag.AlignVCenter)
        arrow = QLabel("›")
        arrow.setObjectName("requestRowArrow")
        root.addWidget(arrow, 0, Qt.AlignmentFlag.AlignVCenter)


class DeliveryListRow(QFrame):
    def __init__(self, sender, department, document, date, status, protocol, recipient, parent=None):
        super().__init__(parent)
        self.setObjectName("deliveryListRow")
        root = QHBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(10)
        avatar = QLabel((sender.strip()[:1] or "?").upper())
        avatar.setObjectName("requestAvatar")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setFixedSize(38, 38)
        root.addWidget(avatar, 0, Qt.AlignmentFlag.AlignVCenter)
        details = QVBoxLayout()
        details.setSpacing(2)
        who = QLabel(" · ".join(value for value in (department, sender) if value) or _tr("Remetente indisponível"))
        who.setObjectName("requestRowHeading")
        content = QLabel(f"{_tr('Enviou')}: {document}")
        content.setObjectName("requestRowDocument")
        content.setWordWrap(True)
        details.addWidget(who)
        details.addWidget(content)
        trace = QLabel(f"{_tr('Protocolo')}: {protocol} · {_tr('Destinatário')}: {recipient}")
        trace.setWordWrap(True)
        details.addWidget(trace)
        root.addLayout(details, 1)
        right = QVBoxLayout()
        right.setSpacing(3)
        when = QLabel(date)
        when.setObjectName("requestRowDate")
        state = QLabel(status)
        state.setObjectName("requestRowStatus")
        right.addWidget(when, 0, Qt.AlignmentFlag.AlignRight)
        right.addWidget(state, 0, Qt.AlignmentFlag.AlignRight)
        root.addLayout(right)
        self.setMinimumHeight(72)


class DeliveryWorkspaceView(QWidget):
    create_request_requested = pyqtSignal(dict)
    request_status_requested = pyqtSignal(int, str)
    prepare_request_requested = pyqtSignal(int)
    select_documents_requested = pyqtSignal()
    remove_basket_requested = pyqtSignal(int)
    clear_basket_requested = pyqtSignal()
    send_requested = pyqtSignal(dict)
    retry_requested = pyqtSignal(int)
    view_requested = pyqtSignal(int)
    download_requested = pyqtSignal(int)
    add_to_ged_requested = pyqtSignal(int)
    acknowledge_requested = pyqtSignal(int)
    receipt_requested = pyqtSignal(int)
    request_read = pyqtSignal(int)
    preferences_changed = pyqtSignal(bool, bool)
    configure_requested = pyqtSignal()
    refresh_requested = pyqtSignal()

    STATUS_LABELS = {
        "OPEN": "Aguardando atendimento", "IN_PROGRESS": "Em atendimento",
        "ATTENDED": "Pronta para entrega", "DELIVERING": "Em entrega",
        "DELIVERED": "Entregue", "COMPLETED": "Finalizada",
        "CANCELLED": "Cancelada", "OVERDUE": "Prazo vencido",
        "CREATED": "Criada", "QUEUED": "Aguardando envio",
        "SENDING": "Enviando", "VIEWED": "Visualizada",
        "ACKNOWLEDGED": "Recebimento confirmado", "FAILED": "Falha no envio",
    }
    STATUS_TRANSITIONS = {
        "OPEN": ("IN_PROGRESS", "CANCELLED"),
        "IN_PROGRESS": ("ATTENDED", "CANCELLED"),
        "ATTENDED": ("DELIVERING", "CANCELLED"),
        "DELIVERING": ("DELIVERED", "CANCELLED"),
        "DELIVERED": ("COMPLETED",),
        "COMPLETED": (), "CANCELLED": (),
    }

    def __init__(self):
        super().__init__()
        self.setObjectName("deliveryWorkspace")
        self._can_acknowledge = False
        self._can_update_request = False
        self._can_send = False
        self._setup()

    def _setup(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(8)
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel(_tr("Solicitações e Entregas"))
        title.setObjectName("deliveryTitle")
        titles.addWidget(title)
        subtitle = QLabel(_tr("Solicite, prepare, envie e acompanhe documentos por protocolo."))
        subtitle.setObjectName("deliverySubtitle")
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch()
        self.configure = QPushButton(_tr("Configurar LAN"))
        IconProvider.apply(self.configure, "provider_settings")
        self.configure.clicked.connect(self.configure_requested.emit)
        self.refresh_button = QPushButton(_tr("Atualizar"))
        IconProvider.apply(self.refresh_button, "cloud_sync")
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        header.addWidget(self.configure)
        header.addWidget(self.refresh_button)
        root.addLayout(header)

        self._requests = []
        self._request_info = {}
        self._current_user_id = None
        self._user_names = {}
        self._departments = {}
        self._request_protocols = {}
        self._unread = set()
        self._stage = 0
        self.flow = FlowStepIndicator()
        root.addWidget(self.flow)
        self.flow.step_clicked.connect(self._select_stage)

        secondary = QHBoxLayout()
        secondary.setSpacing(6)
        for text, index in (("Criadas por mim", 2), ("Recebidos", 6), ("Enviados", 5), ("Histórico", 8)):
            button = QPushButton(_tr(text))
            button.setObjectName("deliveryShortcut")
            button.clicked.connect(lambda _checked=False, i=index: self._secondary_panel(i))
            secondary.addWidget(button, 1)
        self.sound_check = QCheckBox(_tr("Som para novas solicitações"))
        self.animation_check = QCheckBox(_tr("Animação para novas solicitações"))
        for check in (self.sound_check, self.animation_check):
            check.setChecked(True)
            check.toggled.connect(lambda: self.preferences_changed.emit(self.sound_check.isChecked(), self.animation_check.isChecked()))
            secondary.addWidget(check)
        root.addLayout(secondary)

        self.tabs = WorkspacePanels()
        root.addWidget(self.tabs, 1)
        self.overview_list = QListWidget()
        self.tabs.addTab(self._list_panel(self.overview_list), "Caixa de entrada")
        self.request_panel = self._requests_tab()
        self.tabs.addTab(self.request_panel, "Solicitações recebidas")
        self.created_list = QListWidget()
        self.tabs.addTab(self._list_panel(self.created_list), "Criadas por mim")
        self.attending_list = QListWidget()
        self.tabs.addTab(self._list_panel(self.attending_list), "Em atendimento")
        self.waiting_list = QListWidget()
        self.tabs.addTab(self._list_panel(self.waiting_list), "Aguardando entrega")
        self.sent_list = QListWidget()
        self.sent_list.setObjectName("deliverySentList")
        self.sent_list.currentItemChanged.connect(self._sent_selected)
        self.tabs.addTab(self._sent_tab(), "Enviados")
        self.inbox_list = QListWidget()
        self.inbox_list.setObjectName("deliveryInboxList")
        self.inbox_list.currentItemChanged.connect(self._inbox_selected)
        self.tabs.addTab(self._inbox_tab(), "Documentos recebidos")
        self.basket_panel = self._basket_tab()
        self.tabs.addTab(self.basket_panel, "Cesta de documentos")
        self.history_list = QListWidget()
        self.tabs.addTab(self._list_panel(self.history_list), "Histórico")
        status_row = QHBoxLayout()
        self.transfer_icon = QLabel()
        self.transfer_icon.setPixmap(IconProvider.icon("deliveries").pixmap(18, 18))
        self.transfer_icon.setVisible(False)
        self.status = QLabel(_tr("Pronto"))
        self.status.setObjectName("deliveryStatus")
        status_row.addWidget(self.transfer_icon)
        status_row.addWidget(self.status, 1)
        self.transfer_progress = QProgressBar()
        self.transfer_progress.setObjectName("deliveryTransferProgress")
        self.transfer_progress.setMaximumWidth(220)
        self.transfer_progress.setTextVisible(True)
        self.transfer_progress.hide()
        status_row.addWidget(self.transfer_progress)
        root.addLayout(status_row)
        self._select_stage(0)

    def _requests_tab(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        toolbar = QHBoxLayout()
        self.request_heading = QLabel(_tr("Solicitações (Entrada)"))
        self.request_heading.setObjectName("requestSectionTitle")
        toolbar.addWidget(self.request_heading)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(_tr("Pesquisar por solicitante, departamento, documento ou protocolo..."))
        self.search.textChanged.connect(self._populate_stage)
        toolbar.addWidget(self.search, 1)
        self.new_request_button = QPushButton(_tr("Nova solicitação"))
        self.new_request_button.setObjectName("deliveryPrimary")
        IconProvider.apply(self.new_request_button, "new")
        self.new_request_button.clicked.connect(self._show_create_form)
        toolbar.addWidget(self.new_request_button)
        layout.addLayout(toolbar)

        self.request_pages = QStackedWidget()
        self.requests_list = QListWidget()
        self.requests_list.setObjectName("requestInboxList")
        self.requests_list.setSpacing(3)
        self.requests_list.currentItemChanged.connect(self._request_selected)
        self.detail_panel = self._request_details()
        self.request_browse_page = QSplitter(Qt.Orientation.Horizontal)
        self.request_browse_page.setObjectName("requestDetailsSplitter")
        self.request_browse_page.addWidget(self.requests_list)
        self.request_browse_page.addWidget(self.detail_panel)
        self.request_browse_page.setStretchFactor(0, 3)
        self.request_browse_page.setStretchFactor(1, 2)
        self.request_browse_page.setSizes([650, 430])
        self.create_form_page = self._create_form()
        self.request_pages.addWidget(self.request_browse_page)
        self.request_pages.addWidget(self.create_form_page)
        layout.addWidget(self.request_pages, 1)
        return panel

    def _request_details(self):
        frame = QFrame()
        frame.setObjectName("requestDetailsPanel")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(7)
        heading = QLabel(_tr("Detalhes da solicitação"))
        heading.setObjectName("requestDetailsHeading")
        layout.addWidget(heading)
        self.detail_values = {}
        form = QFormLayout()
        form.setVerticalSpacing(5)
        for key, label in (("requester", "Solicitante"), ("department", "Departamento"), ("document", "Documento solicitado"), ("created", "Data da solicitação"), ("assignee", "Responsável"), ("due", "Prazo"), ("protocol", "Protocolo"), ("status", "Situação")):
            value = QLabel("—")
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setObjectName("requestDetailValue")
            self.detail_values[key] = value
            form.addRow(_tr(label), value)
        layout.addLayout(form)
        self.detail_description = QTextEdit()
        self.detail_description.setReadOnly(True)
        self.detail_description.setMaximumHeight(90)
        self.detail_description.setPlaceholderText(_tr("Sem descrição"))
        layout.addWidget(QLabel(_tr("Descrição")))
        layout.addWidget(self.detail_description)
        self.start_request_button = QPushButton(_tr("Iniciar atendimento"))
        self.start_request_button.setObjectName("deliveryPrimary")
        self.start_request_button.clicked.connect(self._start_request)
        layout.addWidget(self.start_request_button)
        actions = QHBoxLayout()
        self.request_status = QComboBox()
        self.request_status.addItem(_tr("Selecione uma ação"), None)
        self.request_status.currentIndexChanged.connect(self._sync_request_action)
        actions.addWidget(self.request_status, 1)
        self.update_request_button = QPushButton(_tr("Atualizar estado"))
        self.update_request_button.clicked.connect(self._request_update)
        actions.addWidget(self.update_request_button)
        layout.addLayout(actions)
        self.prepare_request_button = QPushButton(_tr("Preparar entrega da solicitação"))
        IconProvider.apply(self.prepare_request_button, "documents")
        self.prepare_request_button.clicked.connect(lambda: self._emit_id(self.requests_list, self.prepare_request_requested))
        layout.addWidget(self.prepare_request_button)
        layout.addStretch(1)
        return frame

    def _create_form(self):
        panel = QFrame()
        panel.setObjectName("requestCreatePanel")
        layout = QVBoxLayout(panel)
        heading = QLabel(_tr("Nova solicitação"))
        heading.setObjectName("requestDetailsHeading")
        layout.addWidget(heading)
        form = QFormLayout()
        self.request_title = QLineEdit()
        self.request_description = QTextEdit()
        self.request_description.setMaximumHeight(120)
        self.assignee = QComboBox()
        self.assignee.addItem(_tr("Sem responsável"), None)
        self.due = QDateTimeEdit()
        self.due.setCalendarPopup(True)
        self.due.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.use_due = QCheckBox(_tr("Definir prazo"))
        self.use_due.toggled.connect(self.due.setEnabled)
        self.due.setEnabled(False)
        form.addRow(_tr("Documento solicitado"), self.request_title)
        form.addRow(_tr("Descrição"), self.request_description)
        form.addRow(_tr("Responsável"), self.assignee)
        form.addRow(self.use_due)
        form.addRow(_tr("Prazo"), self.due)
        layout.addLayout(form)
        layout.addStretch(1)
        actions = QHBoxLayout()
        back = QPushButton(_tr("Voltar à lista"))
        back.clicked.connect(lambda: self.request_pages.setCurrentWidget(self.request_browse_page))
        self.create_request_button = QPushButton(_tr("Criar solicitação"))
        self.create_request_button.setObjectName("deliveryPrimary")
        self.create_request_button.clicked.connect(self._create_request)
        actions.addWidget(back)
        actions.addStretch()
        actions.addWidget(self.create_request_button)
        layout.addLayout(actions)
        return panel

    def _basket_tab(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        self.basket_list = QListWidget()
        layout.addWidget(self.basket_list)
        self.basket_summary = QLabel(_tr("0 documento(s) · 0 B"))
        layout.addWidget(self.basket_summary)
        row = QHBoxLayout()
        self.select_documents_button = QPushButton(_tr("Selecionar documentos"))
        IconProvider.apply(self.select_documents_button, "documents")
        self.select_documents_button.clicked.connect(self.select_documents_requested.emit)
        remove = QPushButton(_tr("Remover item"))
        remove.clicked.connect(self._remove_basket)
        clear = QPushButton(_tr("Limpar cesta"))
        clear.clicked.connect(self.clear_basket_requested.emit)
        self.basket_edit_buttons = [self.select_documents_button, remove, clear]
        for button in (self.select_documents_button, remove, clear): row.addWidget(button)
        layout.addLayout(row)
        form = QFormLayout()
        self.recipient = QComboBox()
        self.peer = QComboBox()
        self.message = QLineEdit()
        form.addRow(_tr("Destinatário"), self.recipient)
        form.addRow(_tr("Instalação"), self.peer)
        form.addRow(_tr("Mensagem"), self.message)
        layout.addLayout(form)
        self.send_button = QPushButton(_tr("Enviar e gerar protocolo"))
        self.send_button.setObjectName("deliveryPrimary")
        IconProvider.apply(self.send_button, "import")
        self.send_button.clicked.connect(lambda: self.send_requested.emit({"recipient_user_id": self.recipient.currentData(), "recipient_instance_id": self.peer.currentData(), "message": self.message.text()}))
        layout.addWidget(self.send_button)
        return panel

    def _sent_tab(self):
        panel = self._list_panel(self.sent_list)
        row = QHBoxLayout()
        self.retry = QPushButton(_tr("Tentar novamente"))
        self.retry.clicked.connect(lambda: self._emit_id(self.sent_list, self.retry_requested))
        self.sent_receipt = QPushButton(_tr("Visualizar comprovante de recebimento"))
        self.sent_receipt.clicked.connect(lambda: self._emit_id(self.sent_list, self.receipt_requested))
        self.sent_receipt.setVisible(False)
        row.addWidget(self.retry)
        row.addWidget(self.sent_receipt)
        row.addStretch()
        panel.layout().addLayout(row)
        return panel

    def _inbox_tab(self):
        panel = self._list_panel(self.inbox_list)
        row = QHBoxLayout()
        for text, signal in (("Visualizar", self.view_requested), ("Download", self.download_requested), ("Adicionar ao SmartFile", self.add_to_ged_requested)):
            button = QPushButton(_tr(text))
            button.clicked.connect(lambda _checked=False, s=signal: self._emit_id(self.inbox_list, s))
            row.addWidget(button)
        self.confirm_receipt = QPushButton(_tr("Confirmar recebimento"))
        self.confirm_receipt.setObjectName("deliveryPrimary")
        self.confirm_receipt.clicked.connect(lambda: self._emit_id(self.inbox_list, self.acknowledge_requested))
        row.addWidget(self.confirm_receipt)
        self.inbox_receipt = QPushButton(_tr("Ver comprovante"))
        self.inbox_receipt.clicked.connect(lambda: self._emit_id(self.inbox_list, self.receipt_requested))
        self.inbox_receipt.setEnabled(False)
        row.addWidget(self.inbox_receipt)
        panel.layout().addLayout(row)
        return panel

    @staticmethod
    def _list_panel(widget):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(widget)
        return panel

    def set_members(self, members):
        self.assignee.clear()
        self.assignee.addItem(_tr("Sem responsável"), None)
        self.recipient.clear()
        self._member_names = {}
        for user in members:
            self.assignee.addItem(user.display_name, user.id)
            self.recipient.addItem(user.display_name, user.id)
            self._member_names[user.id] = user.display_name

    def set_peers(self, peers):
        self.peer.clear()
        for peer in peers:
            self.peer.addItem(f"{peer.device_name} · {peer.current_ip}:{peer.http_port}", peer.instance_id)

    def select_delivery_target(self, user_id, instance_id):
        user_index = self.recipient.findData(user_id)
        peer_index = self.peer.findData(instance_id)
        if user_index >= 0: self.recipient.setCurrentIndex(user_index)
        if peer_index >= 0: self.peer.setCurrentIndex(peer_index)
        self.flow.select(2)
        self.tabs.setCurrentWidget(self.basket_panel)

    def _secondary_panel(self, index):
        if index in (5, 6): self.flow.select(3)
        self.tabs.setCurrentIndex(index)

    def set_requests(self, requests, current_user_id, user_names=None, departments=None, protocols=None):
        self._requests = list(requests)
        self._current_user_id = current_user_id
        if user_names is not None:
            self._user_names = dict(user_names)
        if departments is not None:
            self._departments = dict(departments)
        if protocols is not None:
            self._request_protocols = dict(protocols)
        self.created_list.clear()
        self.attending_list.clear()
        self.waiting_list.clear()
        self.overview_list.clear()
        for request in requests:
            status = _tr(self.STATUS_LABELS.get(request.status, "Situação indisponível"))
            text = f"{status} · {request.title}"
            if request.requested_by_user_id == current_user_id: self.created_list.addItem(self._item(text, request.id, request.status))
            if request.status == "IN_PROGRESS": self.attending_list.addItem(self._item(text, request.id, request.status))
            if request.status in {"ATTENDED", "OVERDUE"}: self.waiting_list.addItem(self._item(text, request.id, request.status))
        self._populate_stage()

    def set_unread(self, unread):
        if self._unread != set(unread):
            self._unread = set(unread)
            self._populate_stage()

    def _populate_stage(self, *_):
        selected = self.requests_list.currentItem()
        selected_id = selected.data(Qt.ItemDataRole.UserRole) if selected else None
        self.requests_list.blockSignals(True)
        self.requests_list.clear()
        counts = [0] * 5
        query = self.search.text().strip().casefold()
        for request in self._requests:
            stage = request_stage(getattr(request, "operational_status", None) or request.status)
            counts[stage] += 1
            if stage != self._stage:
                continue
            name = self._user_names.get(request.requested_by_user_id, _tr("Solicitante indisponível"))
            department = self._departments.get(request.requested_by_user_id, "")
            protocol = self._request_protocols.get(request.id, "")
            if query and not any(query in value.casefold() for value in (name, department, request.title, protocol)):
                continue
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, request.id)
            item.setData(Qt.ItemDataRole.UserRole + 1, request.status)
            item.setData(Qt.ItemDataRole.AccessibleTextRole,
                f"{department} {name}. {_tr('Solicitou')}: {request.title}. "
                f"{_local_datetime(getattr(request, 'created_at', None), short=True)}. "
                f"{_tr(self.STATUS_LABELS.get(request.status, 'Situação indisponível'))}"
            )
            row = RequestListRow(request, name, department, request.id in self._unread)
            item.setSizeHint(row.sizeHint())
            self.requests_list.addItem(item)
            self.requests_list.setItemWidget(item, row)
        for index in range(self.requests_list.count()):
            if self.requests_list.item(index).data(Qt.ItemDataRole.UserRole) == selected_id:
                self.requests_list.setCurrentRow(index)
                break
        self.requests_list.blockSignals(False)
        self.flow.set_counts(counts, len(self._unread))
        self.request_heading.setText(_tr(("Solicitações (Entrada)", "Solicitações (Atendimento)", "Solicitações (Preparação)", "Solicitações (Entrega)", "Solicitações (Finalizadas)")[self._stage]))
        current = self.requests_list.currentItem()
        for index in range(self.requests_list.count()):
            row = self.requests_list.itemWidget(self.requests_list.item(index))
            if row is not None:
                row.setProperty("selected", "true" if self.requests_list.item(index) is current else "false")
                row.style().unpolish(row)
                row.style().polish(row)
        if current is None:
            self._clear_details()
        else:
            self._request_selected(current, read=False)

    def _select_stage(self, index):
        self._stage = index
        self.request_pages.setCurrentWidget(self.request_browse_page)
        self._populate_stage()
        self.tabs.setCurrentWidget(self.request_panel)
        self.prepare_request_button.setVisible(index == 2)

    def _show_create_form(self):
        self.request_pages.setCurrentWidget(self.create_form_page)

    def _create_request(self):
        self.create_request_requested.emit({
            "title": self.request_title.text(),
            "description": self.request_description.toPlainText(),
            "assigned_to_user_id": self.assignee.currentData(),
            "due_at": self.due.dateTime().toPyDateTime().astimezone().isoformat() if self.use_due.isChecked() else None,
        })

    def request_created(self):
        self.request_title.clear()
        self.request_description.clear()
        self.use_due.setChecked(False)
        self.request_pages.setCurrentWidget(self.request_browse_page)
        self.flow.select(0)

    def _clear_details(self):
        for value in self.detail_values.values(): value.setText("—")
        self.detail_description.clear()
        self.start_request_button.setVisible(False)
        self.start_request_button.setEnabled(False)
        self.update_request_button.setEnabled(False)
        self.request_status.setEnabled(False)
        self.prepare_request_button.setEnabled(False)

    def _request_selected(self, item, *_, read=True):
        if item is None:
            self._clear_details()
            return
        request_id = int(item.data(Qt.ItemDataRole.UserRole))
        request = next((row for row in self._requests if row.id == request_id), None)
        if request is None:
            self._clear_details()
            return
        if read:
            self.request_read.emit(request_id)
        requester = self._user_names.get(request.requested_by_user_id, _tr("Solicitante indisponível"))
        self.detail_values["requester"].setText(requester)
        self.detail_values["department"].setText(self._departments.get(request.requested_by_user_id) or "—")
        self.detail_values["document"].setText(request.title)
        self.detail_values["created"].setText(_local_datetime(getattr(request, "created_at", None)))
        self.detail_values["assignee"].setText(self._user_names.get(request.assigned_to_user_id, _tr("Sem responsável")))
        self.detail_values["due"].setText(_local_datetime(getattr(request, "due_at", None)))
        self.detail_values["protocol"].setText(self._request_protocols.get(request.id, "—"))
        self.detail_values["status"].setText(_tr(self.STATUS_LABELS.get(request.status, "Situação indisponível")))
        self.detail_description.setPlainText(getattr(request, "description", None) or "")
        operational_status = getattr(request, "operational_status", None) or request.status
        self.start_request_button.setVisible(operational_status == "OPEN")
        self.start_request_button.setEnabled(operational_status == "OPEN" and self._can_update_request)
        self.request_status.clear()
        self.request_status.addItem(_tr("Selecione uma ação"), None)
        for code in self.STATUS_TRANSITIONS.get(operational_status, ()):
            self.request_status.addItem(_tr(self.STATUS_LABELS[code]), code)
        self.request_status.setCurrentIndex(0)
        self.request_status.setEnabled(self._can_update_request)
        self._sync_request_action()
        self.prepare_request_button.setEnabled(self._can_update_request and self._can_send and self._stage == 2)

    def _start_request(self):
        if not self._can_update_request:
            return
        self._emit_id(
            self.requests_list,
            lambda request_id: self.request_status_requested.emit(request_id, "IN_PROGRESS"),
        )

    def _sync_request_action(self, *_):
        self.update_request_button.setEnabled(
            self._can_update_request and self.requests_list.currentItem() is not None
            and self.request_status.currentData() is not None
        )

    def set_alert_preferences(self, sound, animation):
        for check, value in ((self.sound_check, sound), (self.animation_check, animation)):
            check.blockSignals(True)
            check.setChecked(value)
            check.blockSignals(False)

    def set_deadline_enabled(self, enabled):
        self.use_due.setVisible(bool(enabled))
        self.due.setVisible(bool(enabled))

    def set_basket(self, basket):
        self.basket_list.clear()
        for item in basket.items: self.basket_list.addItem(self._item(f"{item.logical_name} · {item.size / 1024:.1f} KB", item.document_id, ""))
        self.basket_summary.setText(_tr("{count} documento(s) · {size:.1f} KB").format(count=len(basket.items), size=basket.total_size / 1024))

    def set_deliveries(self, outgoing, incoming, receipt_delivery_ids=(), user_names=None, departments=None, document_names=None):
        receipt_delivery_ids = set(receipt_delivery_ids)
        user_names = user_names or {}
        departments = departments or {}
        document_names = document_names or {}
        self.sent_list.clear()
        self.inbox_list.clear()
        for delivery in outgoing:
            sender = user_names.get(delivery.sender_user_id, _tr("Remetente indisponível"))
            department = departments.get(delivery.sender_user_id, "")
            recipient = user_names.get(delivery.recipient_user_id, _tr("Destinatário indisponível"))
            docs = document_names.get(delivery.id, "")
            contents = docs or _tr("Nenhum arquivo")
            item = self._delivery_item(delivery, sender, department, recipient, contents)
            item.setData(Qt.ItemDataRole.UserRole + 2, delivery.id in receipt_delivery_ids)
            self.sent_list.addItem(item)
            self.sent_list.setItemWidget(item, self._delivery_row(delivery, sender, department, recipient, contents))
        for delivery in incoming:
            sender = user_names.get(delivery.sender_user_id, _tr("Remetente indisponível"))
            department = departments.get(delivery.sender_user_id, "")
            recipient = user_names.get(delivery.recipient_user_id, _tr("Destinatário indisponível"))
            docs = document_names.get(delivery.id, "")
            contents = docs or _tr("Nenhum arquivo")
            item = self._delivery_item(delivery, sender, department, recipient, contents)
            item.setData(Qt.ItemDataRole.UserRole + 2, delivery.id in receipt_delivery_ids)
            self.inbox_list.addItem(item)
            self.inbox_list.setItemWidget(item, self._delivery_row(delivery, sender, department, recipient, contents))
            if delivery.status in {"DELIVERED", "VIEWED", "ACKNOWLEDGED"}:
                self.overview_list.addItem(self._delivery_item(delivery, sender, department, recipient, contents))

    def _delivery_item(self, delivery, sender, department, recipient, contents):
        item = self._item(
            f"{' · '.join(value for value in (department, sender) if value)}. "
            f"{_tr('Enviou')}: {contents}. "
            f"{_local_datetime(delivery.created_at, short=True)}. "
            f"{_tr(self.STATUS_LABELS.get(delivery.status, 'Situação indisponível'))}. "
            f"{_tr('Protocolo')}: {delivery.protocol_number}. {_tr('Destinatário')}: {recipient}",
            delivery.id, delivery.status,
        )
        item.setData(Qt.ItemDataRole.AccessibleTextRole, item.text())
        item.setSizeHint(QSize(360, 72))
        return item

    def _delivery_row(self, delivery, sender, department, recipient, contents):
        return DeliveryListRow(
            sender, department, contents,
            _local_datetime(delivery.created_at, short=True),
            _tr(self.STATUS_LABELS.get(delivery.status, "Situação indisponível")),
            delivery.protocol_number, recipient,
        )

    def set_history(self, events):
        self.history_list.clear()
        for event in events:
            self.history_list.addItem(f"{_local_datetime(event.created_at)} · {event.description}")

    def show_status(self, message):
        self.transfer_progress.hide()
        lowered = str(message).lower()
        icon = (
            "viewer_validate" if "confirmado" in lowered or "sucesso" in lowered else
            "cancel" if "falha" in lowered or "indisponível" in lowered or "erro" in lowered else
            "history" if "fila" in lowered or "aguardando" in lowered else None
        )
        if icon:
            self.transfer_icon.setPixmap(IconProvider.icon(icon).pixmap(18, 18))
        self.transfer_icon.setVisible(bool(icon))
        self.status.setText(message)

    def show_transfer_progress(self, value: int, message: str) -> None:
        self.transfer_icon.show()
        self.transfer_progress.show()
        if value < 0:
            self.transfer_progress.setRange(0, 0)
            self.status.setText(message)
            return
        self.transfer_progress.setRange(0, 100)
        self.transfer_progress.setValue(max(0, min(100, value)))
        if value >= 100:
            self.status.setText(message)
        else:
            self.status.setText(f"{message} — {value}% dos bytes transferidos")

    def set_permissions(self, context):
        can_request = context.has_permission("document.request.create")
        self._can_update_request = context.has_permission("document.request.update")
        self._can_send = context.has_permission("delivery.create") and context.has_permission("delivery.send")
        retry_pending = getattr(self, "_retry_pending", False)
        self._can_acknowledge = context.has_permission("delivery.acknowledge")
        self.new_request_button.setEnabled(can_request)
        self.create_request_button.setEnabled(can_request)
        selected = self.requests_list.currentItem()
        selected_id = selected.data(Qt.ItemDataRole.UserRole) if selected else None
        selected_request = next((request for request in self._requests if request.id == selected_id), None)
        operational_status = (
            getattr(selected_request, "operational_status", None) or selected_request.status
            if selected_request is not None else None
        )
        self.start_request_button.setVisible(operational_status == "OPEN")
        self.start_request_button.setEnabled(self._can_update_request and operational_status == "OPEN")
        self.request_status.setEnabled(self._can_update_request)
        self._sync_request_action()
        for button in getattr(self, "basket_edit_buttons", ()):
            button.setEnabled(self._can_send and not retry_pending)
        self.send_button.setEnabled(self._can_send)
        self.configure.setVisible(context.has_permission("delivery.configure"))

    def set_retry_pending(self, pending: bool) -> None:
        self._retry_pending = bool(pending)
        allowed = getattr(self, "_can_send", False)
        for button in getattr(self, "basket_edit_buttons", ()):
            button.setEnabled(allowed and not pending)
        self.send_button.setText(_tr("Tentar novamente") if pending else _tr("Enviar e gerar protocolo"))
        self.send_button.setEnabled(allowed)

    def _request_update(self):
        status = self.request_status.currentData()
        if status is None:
            return
        self._emit_id(self.requests_list, lambda value: self.request_status_requested.emit(value, str(status)))

    def _remove_basket(self):
        self._emit_id(self.basket_list, self.remove_basket_requested)

    @staticmethod
    def _item(text, id_value, status):
        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, id_value)
        item.setData(Qt.ItemDataRole.UserRole + 1, status)
        return item

    @staticmethod
    def _emit_id(widget, signal):
        item = widget.currentItem()
        if item:
            signal.emit(int(item.data(Qt.ItemDataRole.UserRole))) if hasattr(signal, "emit") else signal(int(item.data(Qt.ItemDataRole.UserRole)))

    def select_tab(self, key):
        targets = {"received": self.inbox_list, "sent": self.sent_list, "history": self.history_list}
        widget = targets.get(key)
        if widget is not None:
            if key in {"received", "sent"}: self.flow.select(3)
            self.tabs.setCurrentWidget(widget.parentWidget())

    def _sent_selected(self, item, *_):
        self._mark_delivery_selection(self.sent_list)
        status = str(item.data(Qt.ItemDataRole.UserRole + 1)) if item else ""
        can_retry = bool(item and status in {"FAILED", "QUEUED"})
        self.retry.setVisible(can_retry)
        self.retry.setEnabled(can_retry)
        has_receipt = bool(item and item.data(Qt.ItemDataRole.UserRole + 2))
        self.sent_receipt.setVisible(has_receipt)
        self.sent_receipt.setEnabled(has_receipt)

    def _inbox_selected(self, item, *_):
        self._mark_delivery_selection(self.inbox_list)
        status = str(item.data(Qt.ItemDataRole.UserRole + 1)) if item else ""
        has_receipt = bool(item and item.data(Qt.ItemDataRole.UserRole + 2))
        self.confirm_receipt.setEnabled(bool(item and self._can_acknowledge and status in {"DELIVERED", "VIEWED"} and not has_receipt))
        self.inbox_receipt.setEnabled(has_receipt)

    @staticmethod
    def _mark_delivery_selection(widget):
        for index in range(widget.count()):
            row = widget.itemWidget(widget.item(index))
            if row is not None:
                row.setProperty("selected", "true" if widget.item(index) is widget.currentItem() else "false")
                row.style().unpolish(row)
                row.style().polish(row)
