from PyQt6.QtCore import Qt, QEvent
from PyQt6.QtGui import QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                             QMessageBox, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from app.ui.icon_provider import IconProvider
from app.i18n.translator import tr
from app.themes.catalog import apply_theme
from PyQt6.QtWidgets import QApplication


class SettingsCenter(QDialog):
    """Central de acesso aos fluxos existentes, sem persistência paralela."""

    def __init__(self, context, features, actions, parent=None, *, preferences=None, language=None):
        super().__init__(parent)
        self.context, self.features, self.actions = context, features, actions
        self.preferences, self.language = preferences, language
        self._text_bindings = []
        self._bind(self.setWindowTitle, 'Configurações — SmartFile')
        self.setObjectName('settingsCenter')
        self.resize(1000, 680)
        self.setMinimumSize(780, 520)
        root = QVBoxLayout(self)
        title = QLabel(); self._bind(title.setText, 'Configurações'); title.setObjectName('registrationTitle')
        root.addWidget(title)
        subtitle = QLabel(); self._bind(subtitle.setText, 'Gerencie sua conta e os recursos disponíveis neste espaço.')
        subtitle.setObjectName('registrationHint'); root.addWidget(subtitle)
        body = QHBoxLayout(); root.addLayout(body, 1)
        self.categories = QListWidget(); self.categories.setObjectName('settingsCategories')
        self.categories.setMinimumWidth(200); self.categories.setMaximumWidth(245)
        body.addWidget(self.categories)
        self.pages = QStackedWidget(); body.addWidget(self.pages, 1)
        organization = context.active_organization
        individual = getattr(organization, 'usage_type', 'INDIVIDUAL') != 'ORGANIZATION'
        allowed = context.has_permission
        self._account_page()
        if not individual and allowed('organization.update'):
            self._page('Organização', 'organization', 'Configurações da organização',
                       f"Organização ativa: {getattr(organization, 'name', '')}", [('Editar organização', 'organization')])
        self._appearance_page()
        self._language_page()
        if allowed('organization.update'):
            names = ', '.join(feature.name for feature in features.features) or 'Nenhum'
            self._page('Recursos', 'folder', 'Recursos do espaço ativo', f'Perfil: {features.profile_name}\nHabilitados: {names}', [('Configurar recursos', 'organization')])
        if not individual and features.has('access_control') and allowed('member.view'):
            self._page('Colaboradores', 'user', 'Colaboradores', 'Gerencie os integrantes da organização ativa.', [('Gerenciar colaboradores', 'members')])
            if allowed('department.view'):
                self._page('Departamentos', 'organization', 'Departamentos', 'Gerencie setores e seus integrantes.', [('Gerenciar departamentos', 'departments')])
            self._page('Permissões', 'lock', 'Permissões', 'Os papéis e permissões são gerenciados junto aos colaboradores.', [('Gerenciar permissões', 'members')])
        if not individual and features.has('access_control') and allowed('studio.view') and 'studio' in actions:
            self._page('Configuração documental', 'documents', 'SmartFile Studio',
                       'Configure padrões JSON e ensaie a classificação documental sem alterar o acervo.',
                       [('Abrir SmartFile Studio', 'studio')])
        else:
            self._page('Configuração documental', 'documents', 'Configuração documental', 'Não há configurações adicionais disponíveis nesta entrega.', [])
        if features.has('cloud_sync') and allowed('cloud.configure_provider'):
            self._page('Armazenamento e nuvem', 'cloud_sync', 'Instalação e nuvem', 'As credenciais do aplicativo são compartilhadas nesta instalação.', [('Configurar provedor', 'provider')])
        if context.is_system_admin():
            self._page('Backup e recuperação', 'save', 'Backup e recuperação', 'Operações da instalação, abrangendo todas as organizações.', [('Criar backup', 'backup'), ('Restaurar backup', 'restore')])
        security = [('Alterar senha', 'password'), ('Gerar códigos de recuperação', 'recovery')]
        if allowed('session.view'): security.append(('Sessões', 'sessions'))
        self._page('Segurança', 'lock', 'Segurança da conta', 'Gerencie suas credenciais e sessões.', security)
        if not individual and features.has('audit_history') and allowed('audit.view'):
            self._page('Auditoria e histórico', 'history', 'Auditoria da organização', 'Consulte o histórico da organização ativa.', [('Abrir auditoria', 'audit')])
        self._page('Sobre o SmartFile', 'app', 'Sobre o SmartFile', 'SmartFile Desktop', [])
        self.categories.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.categories.setCurrentRow(0)

    def _account_page(self):
        item = QListWidgetItem(IconProvider.icon('user'), '')
        self.categories.addItem(item); self._bind(item.setText, 'Minha conta')
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget(); layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 20); layout.setSpacing(16)
        heading = QLabel(); self._bind(heading.setText, 'Minha conta'); heading.setObjectName('registrationSectionTitle')
        layout.addWidget(heading)
        if self.context.has_permission('profile.view'):
            identity = QHBoxLayout(); identity.setSpacing(16)
            self.account_avatar = QLabel(); self.account_avatar.setObjectName('settingsAccountAvatar')
            self.account_avatar.setFixedSize(72, 72)
            self.account_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
            identity.addWidget(self.account_avatar, 0, Qt.AlignmentFlag.AlignTop)
            fields = QGridLayout(); fields.setHorizontalSpacing(24); fields.setVerticalSpacing(8)
            self.account_values = {}
            for index, (key, title) in enumerate((('display_name', 'Nome completo'), ('username', 'Nome de usuário'), ('email', 'E-mail'), ('phone', 'Telefone'))):
                field = QVBoxLayout(); field.setSpacing(2)
                caption = QLabel(); self._bind(caption.setText, title); caption.setObjectName('settingsAccountCaption')
                value = QLabel(); value.setObjectName('settingsAccountValue'); value.setWordWrap(True)
                value.setTextFormat(Qt.TextFormat.PlainText)
                value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                field.addWidget(caption); field.addWidget(value)
                fields.addLayout(field, index // 2, index % 2)
                self.account_values[key] = value
            fields.setColumnStretch(0, 1); fields.setColumnStretch(1, 1)
            identity.addLayout(fields, 1); layout.addLayout(identity)
            self._refresh_account()
            if self.context.has_permission('profile.update'):
                self._account_button(layout, 'Editar perfil', 'profile')

        section = QLabel(); self._bind(section.setText, 'Segurança da conta'); section.setObjectName('registrationSectionTitle')
        layout.addWidget(section)
        hint = QLabel(); self._bind(hint.setText, 'Gerencie sua senha, recuperação e sessões.')
        hint.setWordWrap(True); hint.setObjectName('registrationHint'); layout.addWidget(hint)
        buttons = QGridLayout(); buttons.setSpacing(8)
        options = [('Alterar senha', 'password'), ('Códigos de recuperação', 'recovery')]
        if self.context.has_permission('session.view'):
            options.append(('Gerenciar sessões', 'sessions'))
        for index, (text, key) in enumerate(options):
            if key in self.actions:
                button = QPushButton(); self._bind(button.setText, text); button.setObjectName('settingsAccount_' + key)
                button.clicked.connect(self.actions[key]); buttons.addWidget(button, index // 2, index % 2)
        buttons.setColumnStretch(0, 1); buttons.setColumnStretch(1, 1)
        layout.addLayout(buttons); layout.addStretch()
        scroll.setWidget(page); self.pages.addWidget(scroll)

    def _account_button(self, layout, text, key):
        if key not in self.actions:
            return
        button = QPushButton(); self._bind(button.setText, text); button.setObjectName('settingsAccount_' + key)
        def open_action():
            self.actions[key]()
            self._refresh_account()
        button.clicked.connect(open_action)
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)

    def _refresh_account(self):
        user = self.context.current_user
        for key, label in self.account_values.items():
            label.setText(str(getattr(user, key, None) or tr('Não informado')))
        path = getattr(user, 'avatar_path', None)
        image = QPixmap(path) if path else QPixmap()
        if not image.isNull():
            size = self.account_avatar.width()
            scaled = image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            avatar = QPixmap(size, size); avatar.fill(Qt.GlobalColor.transparent)
            painter = QPainter(avatar); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            clip = QPainterPath(); clip.addEllipse(0, 0, size, size); painter.setClipPath(clip)
            painter.drawPixmap((size - scaled.width()) // 2, (size - scaled.height()) // 2, scaled); painter.end()
            self.account_avatar.setText(''); self.account_avatar.setPixmap(avatar)
        else:
            self.account_avatar.setPixmap(QPixmap())
            initials = getattr(user, 'avatar_initials', None)
            if not initials:
                initials = ''.join(part[0].upper() for part in (getattr(user, 'display_name', '') or '').split()[:2]) or 'SF'
            self.account_avatar.setText(initials)

    def _page(self, title, icon, heading, description, actions):
        item = QListWidgetItem(IconProvider.icon(icon), ''); self.categories.addItem(item); self._bind(item.setText, title)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(24, 12, 24, 20); layout.setSpacing(14)
        label = QLabel(); self._bind(label.setText, heading); label.setObjectName('registrationSectionTitle'); label.setWordWrap(True); layout.addWidget(label)
        detail = QLabel()
        if title in ('Organização', 'Recursos'):
            detail.setText(description)
        else:
            self._bind(detail.setText, description)
        detail.setWordWrap(True); detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); layout.addWidget(detail)
        for text, key in actions:
            if key in self.actions:
                button = QPushButton(); self._bind(button.setText, text); button.setObjectName('registrationSecondary')
                button.clicked.connect(self.actions[key]); layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(); scroll.setWidget(page); self.pages.addWidget(scroll)

    def _bind(self, setter, source):
        self._text_bindings.append((setter, source))
        setter(tr(source))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.LanguageChange and hasattr(self, '_text_bindings'):
            for setter, source in self._text_bindings:
                setter(tr(source))
            if hasattr(self, 'account_values'):
                self._refresh_account()
            if hasattr(self, 'theme_selector'):
                for index, name in enumerate(('SmartFile', 'Claro', 'Escuro')):
                    self.theme_selector.setItemText(index, tr(name))

    def _language_page(self):
        item = QListWidgetItem(IconProvider.icon('documents'), '')
        self.categories.addItem(item); self._bind(item.setText, 'Idioma')
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget(); layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 20); layout.setSpacing(14)
        title = QLabel(); self._bind(title.setText, 'Idioma'); title.setObjectName('registrationSectionTitle'); layout.addWidget(title)
        hint = QLabel(); self._bind(hint.setText, 'Selecione o idioma da interface. Algumas telas ainda estão em português.')
        hint.setWordWrap(True); layout.addWidget(hint)
        if self.preferences is not None and self.language is not None:
            self.language_selector = QComboBox(); self.language_selector.setObjectName('settingsLanguage')
            for name, code in (('Português (Brasil)', 'pt_BR'), ('English', 'en'), ('Español', 'es')):
                self.language_selector.addItem(name, code)
            self.language_selector.setCurrentIndex(max(0, self.language_selector.findData(self.preferences.language())))
            self.language_selector.currentIndexChanged.connect(self._change_language)
            layout.addWidget(self.language_selector)
        layout.addStretch(); scroll.setWidget(page); self.pages.addWidget(scroll)

    def _change_language(self):
        selected = self.language_selector.currentData()
        previous = self.language.language
        try:
            self.preferences.set_language(selected)
            self.language.set_language(selected)
        except Exception as exc:
            self.language_selector.blockSignals(True)
            self.language_selector.setCurrentIndex(max(0, self.language_selector.findData(previous)))
            self.language_selector.blockSignals(False)
            QMessageBox.warning(self, tr('Erro'), str(exc))

    def _appearance_page(self):
        item = QListWidgetItem(IconProvider.icon('image'), '')
        self.categories.addItem(item); self._bind(item.setText, 'Aparência')
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget(); layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 20); layout.setSpacing(14)
        title = QLabel(); self._bind(title.setText, 'Aparência'); title.setObjectName('registrationSectionTitle'); layout.addWidget(title)
        hint = QLabel(); self._bind(hint.setText, 'Selecione o tema da interface.'); hint.setWordWrap(True); layout.addWidget(hint)
        if self.preferences is not None:
            self.theme_selector = QComboBox(); self.theme_selector.setObjectName('settingsTheme')
            for name, code in (('SmartFile', 'smartfile'), ('Claro', 'light'), ('Escuro', 'dark')):
                self.theme_selector.addItem(tr(name), code)
            self.theme_selector.setCurrentIndex(max(0, self.theme_selector.findData(self.preferences.theme())))
            self.theme_selector.currentIndexChanged.connect(self._change_theme)
            layout.addWidget(self.theme_selector)
        layout.addStretch(); scroll.setWidget(page); self.pages.addWidget(scroll)

    def _change_theme(self):
        selected = self.theme_selector.currentData()
        previous = self.preferences.theme()
        try:
            self.preferences.set_theme(selected)
            apply_theme(QApplication.instance(), selected)
        except Exception as exc:
            self.theme_selector.blockSignals(True)
            self.theme_selector.setCurrentIndex(max(0, self.theme_selector.findData(previous)))
            self.theme_selector.blockSignals(False)
            QMessageBox.warning(self, tr('Erro'), str(exc))
