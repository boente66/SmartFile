from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                             QMessageBox, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from app.ui.icon_provider import IconProvider
from app.ui.theme_manager import ThemeManager


class ThemePreviewCard(QFrame):
    selected = pyqtSignal(str)

    def __init__(self, theme, title, description, parent=None):
        super().__init__(parent)
        self.theme = theme
        self.setObjectName('themePreviewCard')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(144)
        layout = QVBoxLayout(self); layout.setContentsMargins(13, 12, 13, 12); layout.setSpacing(5)
        self.title = QLabel(title); self.title.setObjectName('themePreviewTitle')
        self.description = QLabel(description); self.description.setObjectName('themePreviewDescription')
        self.sample = QLabel('Aa   SmartFile  ·  Documento.pdf')
        self.sample.setObjectName('themePreviewSample')
        self.action = QLabel('Ação principal     ▰')
        self.action.setObjectName('themePreviewAction')
        self.setAccessibleName(f'Prévia do tema {title}')
        for label in (self.title, self.description, self.sample, self.action):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.title); layout.addWidget(self.description)
        layout.addStretch(); layout.addWidget(self.sample); layout.addWidget(self.action)
        self.apply_tokens(ThemeManager.tokens_for(theme), False)

    def apply_tokens(self, tokens, is_selected):
        accent = tokens['accent']
        self.setProperty('selectedTheme', bool(is_selected))
        self.setStyleSheet(f'''
            QFrame#themePreviewCard {{ background: {tokens['surface']}; color: {tokens['text']};
                border: {'2px' if is_selected else '1px'} solid {accent if is_selected else tokens['border']}; border-radius: 10px; }}
            QLabel#themePreviewTitle {{ color: {tokens['text']}; font-size: 14px; font-weight: 700; border: none; }}
            QLabel#themePreviewDescription {{ color: {tokens['muted']}; font-size: 11px; border: none; }}
            QLabel#themePreviewSample {{ color: {tokens['text']}; background: {tokens['surface_alt']};
                border: 1px solid {tokens['border']}; border-radius: 5px; padding: 5px; }}
            QLabel#themePreviewAction {{ color: #ffffff; background: {accent}; border-radius: 5px;
                padding: 5px 8px; font-weight: 600; }}
        ''')

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.theme)
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.selected.emit(self.theme)
            event.accept()
            return
        super().keyPressEvent(event)


class SettingsCenter(QDialog):
    """Central de acesso aos fluxos existentes, sem persistência paralela."""

    def __init__(self, context, features, actions, parent=None, theme_manager=None):
        super().__init__(parent)
        self.context, self.features, self.actions = context, features, actions
        self.theme_manager = theme_manager
        self.setWindowTitle('Configurações — SmartFile')
        self.setObjectName('settingsCenter')
        self.resize(1000, 680)
        self.setMinimumSize(780, 520)
        root = QVBoxLayout(self)
        title = QLabel('Configurações'); title.setObjectName('registrationTitle')
        root.addWidget(title)
        subtitle = QLabel('Gerencie sua conta e os recursos disponíveis neste espaço.')
        subtitle.setObjectName('registrationHint'); root.addWidget(subtitle)
        body = QHBoxLayout(); root.addLayout(body, 1)
        self.categories = QListWidget(); self.categories.setObjectName('settingsCategories')
        self.categories.setMinimumWidth(200); self.categories.setMaximumWidth(245)
        body.addWidget(self.categories)
        self.pages = QStackedWidget(); body.addWidget(self.pages, 1)
        organization = context.active_organization
        individual = getattr(organization, 'usage_type', 'INDIVIDUAL') != 'ORGANIZATION'
        allowed = context.has_permission
        if not individual and allowed('organization.update') and 'corporate_design' in actions:
            actions = dict(actions)
            actions['organization_design'] = actions['corporate_design']
        self.actions = actions
        self._account_page()
        if not individual and allowed('organization.update'):
            organization_actions = [('Editar organização', 'organization')]
            if 'organization_design' in actions:
                organization_actions.append(('Identidade visual e design corporativo', 'organization_design'))
            self._page('Organização', 'organization', 'Configurações da organização',
                       f"Organização ativa: {getattr(organization, 'name', '')}", organization_actions)
        self._appearance_page()
        self._page('Idioma', 'documents', 'Idioma', 'Ainda não há seleção de idioma disponível.', [])
        if allowed('organization.update'):
            names = ', '.join(feature.name for feature in features.features) or 'Nenhum'
            self._page('Recursos', 'folder', 'Recursos do espaço ativo', f'Perfil: {features.profile_name}\nHabilitados: {names}', [('Configurar recursos', 'organization')])
        if not individual and features.has('access_control') and allowed('member.view'):
            self._page('Colaboradores', 'user', 'Colaboradores', 'Gerencie os integrantes da organização ativa.', [('Gerenciar colaboradores', 'members')])
            self._page('Permissões', 'lock', 'Permissões', 'Os papéis e permissões são gerenciados junto aos colaboradores.', [('Gerenciar permissões', 'members')])
        if 'studio' in actions:
            self._page(
                'Configuração documental', 'documents', 'SmartFile Studio',
                'Publique e administre padrões documentais da organização ativa.',
                [('Abrir SmartFile Studio', 'studio')],
            )
        else:
            self._page(
                'Configuração documental', 'documents', 'Configuração documental',
                'Não há configurações documentais disponíveis para este perfil.', [],
            )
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

    def _appearance_page(self):
        self.categories.addItem(QListWidgetItem(IconProvider.icon('image'), 'Aparência'))
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget(); layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 20); layout.setSpacing(14)
        heading = QLabel('Aparência do SmartFile'); heading.setObjectName('registrationSectionTitle')
        layout.addWidget(heading)
        detail = QLabel('O tema e a cor de destaque são aplicados globalmente e salvos na sua conta.')
        detail.setWordWrap(True); detail.setObjectName('registrationHint'); layout.addWidget(detail)
        form = QGridLayout(); form.setHorizontalSpacing(16); form.setVerticalSpacing(10)
        form.addWidget(QLabel('Tema'), 0, 0)
        self.theme_combo = QComboBox(); self.theme_combo.setObjectName('appearanceTheme')
        self.theme_combo.addItem('Automático do sistema', 'system')
        self.theme_combo.addItem('Claro', 'light'); self.theme_combo.addItem('Escuro', 'dark')
        form.addWidget(self.theme_combo, 0, 1)
        form.addWidget(QLabel('Cor de destaque'), 1, 0)
        self.accent_combo = QComboBox(); self.accent_combo.setObjectName('appearanceAccent')
        self.accent_combo.addItem('Azul', 'blue'); self.accent_combo.addItem('Verde', 'green')
        self.accent_combo.addItem('Violeta', 'violet'); form.addWidget(self.accent_combo, 1, 1)
        layout.addLayout(form)
        previews_title = QLabel('Prévia dos temas · selecione um cartão para aplicar')
        previews_title.setObjectName('registrationSectionTitle'); layout.addWidget(previews_title)
        previews = QGridLayout(); previews.setHorizontalSpacing(10); previews.setVerticalSpacing(10)
        self.theme_preview_cards = {}
        for column, (theme, title, description) in enumerate((
            ('system', 'Automático', 'Segue a aparência do sistema'),
            ('light', 'Claro', 'Superfícies claras e alto contraste'),
            ('dark', 'Escuro', 'Superfícies escuras e foco suave'),
        )):
            card = ThemePreviewCard(theme, title, description)
            card.selected.connect(self._select_theme_preview)
            self.theme_preview_cards[theme] = card
            previews.addWidget(card, 0, column)
            previews.setColumnStretch(column, 1)
        layout.addLayout(previews)
        self.appearance_status = QLabel(''); self.appearance_status.setObjectName('appearanceStatus')
        layout.addWidget(self.appearance_status); layout.addStretch()
        scroll.setWidget(page); self.pages.addWidget(scroll)
        if self.theme_manager:
            theme = self.theme_manager.theme
            accent = self.theme_manager.accent
            self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(theme)))
            self.accent_combo.setCurrentIndex(max(0, self.accent_combo.findData(accent)))
            self.theme_combo.currentIndexChanged.connect(self._apply_appearance)
            self.accent_combo.currentIndexChanged.connect(self._apply_appearance)
            self.theme_combo.currentIndexChanged.connect(self._refresh_theme_previews)
            self.accent_combo.currentIndexChanged.connect(self._refresh_theme_previews)
        self._refresh_theme_previews()

    def _select_theme_preview(self, theme):
        index = self.theme_combo.findData(theme)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
            self._refresh_theme_previews()

    def _refresh_theme_previews(self, *_):
        accent = self.accent_combo.currentData()
        selected = self.theme_combo.currentData()
        for theme, card in self.theme_preview_cards.items():
            tokens = ThemeManager.tokens_for(theme, accent or 'blue')
            card.apply_tokens(tokens, theme == selected)

    def _apply_appearance(self, *_):
        if not self.theme_manager:
            return
        try:
            self.theme_manager.set_preferences(self.theme_combo.currentData(), self.accent_combo.currentData())
            self.appearance_status.setText('Aparência aplicada e salva.')
        except Exception as exc:
            self.appearance_status.setText(str(exc))
            QMessageBox.warning(self, 'Aparência', str(exc))

    def _account_page(self):
        self.categories.addItem(QListWidgetItem(IconProvider.icon('user'), 'Minha conta'))
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget(); layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 20); layout.setSpacing(16)
        heading = QLabel('Minha conta'); heading.setObjectName('registrationSectionTitle')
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
                caption = QLabel(title); caption.setObjectName('settingsAccountCaption')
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

        section = QLabel('Segurança da conta'); section.setObjectName('registrationSectionTitle')
        layout.addWidget(section)
        hint = QLabel('Gerencie sua senha, recuperação e sessões.')
        hint.setWordWrap(True); hint.setObjectName('registrationHint'); layout.addWidget(hint)
        buttons = QGridLayout(); buttons.setSpacing(8)
        options = [('Alterar senha', 'password'), ('Códigos de recuperação', 'recovery')]
        if self.context.has_permission('session.view'):
            options.append(('Gerenciar sessões', 'sessions'))
        for index, (text, key) in enumerate(options):
            if key in self.actions:
                button = QPushButton(text); button.setObjectName('settingsAccount_' + key)
                button.clicked.connect(self.actions[key]); buttons.addWidget(button, index // 2, index % 2)
        buttons.setColumnStretch(0, 1); buttons.setColumnStretch(1, 1)
        layout.addLayout(buttons); layout.addStretch()
        scroll.setWidget(page); self.pages.addWidget(scroll)

    def _account_button(self, layout, text, key):
        if key not in self.actions:
            return
        button = QPushButton(text); button.setObjectName('settingsAccount_' + key)
        def open_action():
            self.actions[key]()
            self._refresh_account()
        button.clicked.connect(open_action)
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)

    def _refresh_account(self):
        user = self.context.current_user
        for key, label in self.account_values.items():
            label.setText(str(getattr(user, key, None) or 'Não informado'))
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
        item = QListWidgetItem(IconProvider.icon(icon), title); self.categories.addItem(item)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        page = QWidget(); layout = QVBoxLayout(page); layout.setContentsMargins(24, 12, 24, 20); layout.setSpacing(14)
        label = QLabel(heading); label.setObjectName('registrationSectionTitle'); label.setWordWrap(True); layout.addWidget(label)
        detail = QLabel(description)
        detail.setWordWrap(True); detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); layout.addWidget(detail)
        for text, key in actions:
            if key in self.actions:
                button = QPushButton(text); button.setObjectName('settingsAction_' + key)
                button.clicked.connect(self.actions[key]); layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(); scroll.setWidget(page); self.pages.addWidget(scroll)
