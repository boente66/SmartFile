from datetime import datetime

from PyQt6.QtWidgets import QDialog,QFileDialog,QInputDialog,QLineEdit,QMessageBox

from app.cloud.cloud_oauth_config_service import CloudOAuthConfigService
from app.services.member_service import MemberService
from app.services.organization_admin_service import OrganizationAdminService
from app.services.profile_service import ProfileService
from app.services.backup_service import BackupService
from app.views.account_menu import AccountMenu
from app.views.change_password_dialog import ChangePasswordDialog
from app.views.cloud_api_settings_dialog import CloudApiSettingsDialog
from app.views.delete_account_dialog import DeleteAccountDialog
from app.views.member_management_view import MemberManagementView
from app.views.organization_dialog import OrganizationDialog
from app.views.organization_management_view import OrganizationManagementView
from app.views.profile_dialog import ProfileDialog
from app.views.settings_center import SettingsCenter
from app.views.department_dialog import DepartmentDialog
from app.services.department_service import DepartmentService
from app.services.user_preferences_service import UserPreferencesService
from app.i18n.translator import language_manager
from app.services.organization_feature_service import OrganizationFeatureService
from app.views.recovery_codes_dialog import RecoveryCodesDialog
from app.workers.backup_worker import BackupWorker, RestorePreparationWorker
from app.services.backup_encryption import MAGIC
from pathlib import Path


class AccountController:
    def __init__(self,main_view,auth_service,app_controller,logout_callback):
        self.main_view=main_view; self.auth=auth_service; self.app_controller=app_controller; self.logout_callback=logout_callback; self.organizations=OrganizationAdminService(auth_service.database,auth_service.session_context); self.members=MemberService(auth_service.database,auth_service.session_context); self.profile=ProfileService(auth_service.database,auth_service.session_context)
        self._restore_preparing=False; self._backup_worker=None; self.menu=AccountMenu(main_view); self.menu.profile_action.triggered.connect(self.edit_profile); self.menu.change_password_action.triggered.connect(self.change_password); self.menu.recovery_codes_action.triggered.connect(self.regenerate_recovery_codes); self.menu.manage_organizations_action.triggered.connect(self.manage_organizations); self.menu.members_action.triggered.connect(lambda:self.manage_members(self.auth.session_context.active_organization.id)); self.menu.sessions_action.triggered.connect(self.show_sessions); self.menu.provider_settings_action.triggered.connect(self.configure_provider); self.menu.backup_action.triggered.connect(self.create_backup); self.menu.delete_account_action.triggered.connect(self.delete_account); self.menu.logout_action.triggered.connect(self.logout_callback); self.menu.aboutToShow.connect(self.refresh); self.refresh()

        self.menu.restore_action.triggered.connect(self.inspect_backup)
        self.menu.settings_action.triggered.connect(self.open_settings)

    def open_settings(self):
        context = self.auth.session_context
        if not context.is_authenticated() or context.active_organization is None:
            return
        features = OrganizationFeatureService(self.auth.database, context).for_organization(context.active_organization)
        settings = self.app_controller.organization_settings_controller
        actions = {
            'profile': self.edit_profile, 'password': self.change_password,
            'recovery': self.regenerate_recovery_codes, 'sessions': self.show_sessions,
            'members': lambda: self.manage_members(context.active_organization.id),
            'departments': self.manage_departments,
            'studio': self.open_studio,
            'provider': self.configure_provider, 'backup': self.create_backup,
            'restore': self.inspect_backup,
        }
        if settings is not None:
            actions['organization'] = settings.open_general_settings
            actions['audit'] = settings.open_security_history
        SettingsCenter(context, features, actions, self.main_view,
                       preferences=UserPreferencesService(self.auth.database, context),
                       language=language_manager()).exec()

    def open_studio(self):
        from app.services.studio_service import StudioService
        from app.views.studio_view import StudioView
        context = self.auth.session_context
        try:
            service = StudioService(self.auth.database, context, context.active_organization.id)
            service.require('studio.view')
            StudioView(service, self.main_view).exec()
        except Exception as exc:
            QMessageBox.warning(self.main_view, "SmartFile Studio", str(exc))

    def manage_departments(self):
        context = self.auth.session_context
        try:
            DepartmentDialog(DepartmentService(self.auth.database, context), self.members,
                             context.active_organization.id, self.main_view).exec()
        except Exception as exc:
            QMessageBox.warning(self.main_view, "Departamentos", str(exc))

    def inspect_backup(self):
        if self._backup_worker and self._backup_worker.isRunning():
            QMessageBox.information(self.main_view, "Backup", "Já existe uma operação de backup em andamento.")
            return
        if not self.auth.session_context.is_system_admin():
            QMessageBox.warning(self.main_view, "Backup", "Somente o administrador pode validar backups.")
            return
        source, _ = QFileDialog.getOpenFileName(self.main_view, "Selecionar backup", "", "Backups SmartFile (*.sfb *.zip)")
        if not source:
            return
        try:
            with Path(source).open('rb') as stream:
                encrypted = stream.read(len(MAGIC)) == MAGIC
        except OSError:
            QMessageBox.warning(self.main_view, "Backup", "Não foi possível abrir o arquivo selecionado.")
            return
        password = None
        if encrypted:
            password, ok = QInputDialog.getText(self.main_view, "Senha do backup", "Informe a senha:", QLineEdit.EchoMode.Password)
            if not ok:
                return
        else:
            QMessageBox.warning(self.main_view, "Backup legado", "Backups ZIP legados não possuem autenticação criptográfica. A integridade será verificada, mas a origem não pode ser comprovada.")
        worker = RestorePreparationWorker(BackupService(self.auth.database, self.auth.session_context), source, self.main_view, password=password)
        self._backup_worker = worker
        worker.progress.connect(lambda _value, message: self.main_view.status.showMessage(message))
        worker.succeeded.connect(self._inspection_succeeded)
        worker.failed.connect(self._backup_failed)
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(self._backup_finished)
        self.menu.backup_action.setEnabled(False)
        self.menu.restore_action.setEnabled(False)
        self._restore_preparing = True
        self.main_view.setEnabled(False)
        worker.start()

    def _inspection_succeeded(self, result):
        import shutil
        from PyQt6.QtWidgets import QApplication
        from app.system.restore_transaction import JOURNAL, schedule_restore
        self._restore_preparing = False
        self.main_view.setEnabled(True)
        stage, info = result
        answer = QMessageBox.question(self.main_view, "Restaurar backup",
            f"Criado em: {info['created_at']}\nArquivos: {info['file_count']}\n"
            f"Autenticado: {'sim' if info['authenticated'] else 'não (ZIP legado)'}\n\n"
            "A restauração substituirá o banco e o acervo atuais. O SmartFile será encerrado; abra-o novamente para concluir. Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes or not self.app_controller.confirm_close():
            shutil.rmtree(stage)
            return
        try:
            schedule_restore(self.auth.database.data_dir, stage)
        except Exception as exc:
            # A publicação do registro pode ter ocorrido mesmo se o fsync falhou.
            # Nesse caso, preserve a área para recuperação na próxima inicialização.
            if (self.auth.database.data_dir / JOURNAL).exists():
                self.main_view.setEnabled(False)
                QMessageBox.warning(self.main_view, "Restauração", f"{exc}\n\nA operação será recuperada ao reiniciar o SmartFile.")
                QApplication.instance().quit()
            else:
                shutil.rmtree(stage, ignore_errors=True)
                QMessageBox.warning(self.main_view, "Restauração", str(exc))
            return
        self.main_view.setEnabled(False)
        self.main_view._skip_close_guard = True
        QMessageBox.information(self.main_view, "Restauração preparada", "O SmartFile será encerrado. Abra-o novamente para concluir a restauração.")
        QApplication.instance().quit()

    def refresh(self):
        context=self.auth.session_context; user=context.current_user; organizations=[o for o,_,_ in self.organizations.list_for_current_user()]; self.menu.set_organizations(organizations,getattr(context.active_organization,"id",None),self.switch_organization); self.menu.apply_permissions(context); self.main_view.set_account(user.display_name if user else "Conta",self.menu)

    def switch_organization(self,organization):
        try:
            self.organizations.activate(organization.id)
            if self.app_controller.document_controller: self.app_controller.document_controller.activate()
            self.refresh()
        except Exception as exc: QMessageBox.warning(self.main_view,"Organização",str(exc))

    def change_password(self):
        dialog=ChangePasswordDialog(self.main_view)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try: self.auth.change_password(dialog.current.text(),dialog.new.text(),dialog.confirmation.text()); QMessageBox.information(self.main_view,"Senha","Senha alterada com sucesso.")
        except Exception as exc: QMessageBox.warning(self.main_view,"Senha",str(exc))

    def regenerate_recovery_codes(self):
        answer = QMessageBox.question(
            self.main_view,
            "Códigos de recuperação",
            "Gerar novos códigos invalidará todos os códigos anteriores. Continuar?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        password, accepted = QInputDialog.getText(
            self.main_view,
            "Confirmar identidade",
            "Informe sua senha atual:",
            QLineEdit.EchoMode.Password,
        )
        if not accepted:
            return
        try:
            codes = self.auth.regenerate_recovery_codes(password)
            RecoveryCodesDialog(codes, self.main_view).exec()
        except Exception as exc:
            QMessageBox.warning(
                self.main_view, "Códigos de recuperação", str(exc)
            )

    def edit_profile(self):
        dialog=ProfileDialog(self.auth.session_context.current_user,self.main_view)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try: self.profile.update(dialog.name.text(),dialog.email.text() or None,dialog.phone.text() or None,dialog.avatar_path,dialog.remove_avatar); self.refresh(); QMessageBox.information(self.main_view,"Perfil","Perfil atualizado.")
        except Exception as exc: QMessageBox.warning(self.main_view,"Perfil",str(exc))

    def manage_organizations(self):
        view=OrganizationManagementView(self.main_view); self._organization_view=view
        view.create_requested.connect(lambda:self._create_organization(view)); view.open_requested.connect(lambda oid:(self.switch_organization(self.auth.organizations.repository.find_by_id(oid)),view.accept())); view.edit_requested.connect(lambda oid:self._edit_organization(view,oid)); view.duplicate_requested.connect(lambda oid:self._duplicate_organization(view,oid)); view.archive_requested.connect(lambda oid:self._archive_organization(view,oid)); view.members_requested.connect(self.manage_members); self._reload_organizations(view); view.exec()

    def _reload_organizations(self,view): view.set_items(self.organizations.list_for_current_user(include_archived=True))
    def _create_organization(self,view):
        dialog=OrganizationDialog(view)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try: self.organizations.create(**dialog.values()); self._reload_organizations(view); self.refresh()
        except Exception as exc: QMessageBox.warning(view,"Organização",str(exc))
    def _edit_organization(self,view,oid):
        organization=self.auth.organizations.repository.find_by_id(oid)
        enabled=self.organizations.features.for_organization(organization).codes
        dialog=OrganizationDialog(view,organization,False,enabled)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:
            values=dialog.values(); updated=self.organizations.update(oid,values["name"],values["description"],values["icon"],values["color"],values["profile_code"],values["enabled_features"])
            if oid==getattr(self.auth.session_context.active_organization,"id",None): self.auth.session_context.set_active_organization(updated)
            self._reload_organizations(view); self.refresh()
        except Exception as exc: QMessageBox.warning(view,"Organização",str(exc))
    def _duplicate_organization(self,view,oid):
        name,ok=QInputDialog.getText(view,"Duplicar estrutura","Nome da nova organização:")
        if ok:
            try:self.organizations.duplicate(oid,name); self._reload_organizations(view); self.refresh()
            except Exception as exc: QMessageBox.warning(view,"Organização",str(exc))
    def _archive_organization(self,view,oid):
        organization=self.auth.organizations.repository.find_by_id(oid); stats=self.organizations.statistics(oid); typed,ok=QInputDialog.getText(view,"Arquivar organização",f"Documentos: {stats['documents']} | Pastas: {stats['folders']} | Membros: {stats['members']}\nDigite exatamente '{organization.name}':")
        if ok:
            try:self.organizations.archive(oid,typed); self._reload_organizations(view); self.refresh()
            except Exception as exc: QMessageBox.warning(view,"Organização",str(exc))

    def manage_members(self,organization_id):
        if organization_id!=self.auth.session_context.active_organization.id: QMessageBox.information(self.main_view,"Organização","Ative a organização antes de gerenciar seus membros."); return
        view=MemberManagementView(self.main_view); self._member_view=view; reload=lambda:view.set_members(self.members.list_members(organization_id)); view.add_requested.connect(lambda:self._add_member(view,organization_id,reload)); view.create_requested.connect(lambda:self._create_member(view,organization_id,reload)); view.role_requested.connect(lambda uid:self._change_role(view,organization_id,uid,reload)); view.deactivate_requested.connect(lambda uid:self._member_action(view,lambda:self.members.deactivate(organization_id,uid),reload)); view.reactivate_requested.connect(lambda uid:self._member_action(view,lambda:self.members.reactivate(organization_id,uid),reload)); view.remove_requested.connect(lambda uid:self._member_action(view,lambda:self.members.remove(organization_id,uid),reload)); view.transfer_requested.connect(lambda uid:self._transfer(view,organization_id,uid,reload)); reload(); view.exec()
    def _add_member(self,view,oid,reload):
        login,ok=QInputDialog.getText(view,"Adicionar usuário","Username ou e-mail:"); role,rok=QInputDialog.getItem(view,"Papel","Papel:",["VIEWER","EDITOR","ADMIN"],0,False)
        if ok and rok:self._member_action(view,lambda:self.members.add_existing(oid,login,role),reload)
    def _create_member(self,view,oid,reload):
        name,ok=QInputDialog.getText(view,"Novo usuário","Nome completo:"); username,uok=QInputDialog.getText(view,"Novo usuário","Username:"); password,pok=QInputDialog.getText(view,"Senha temporária","Senha:",QLineEdit.EchoMode.Password); role,rok=QInputDialog.getItem(view,"Papel","Papel:",["VIEWER","EDITOR","ADMIN"],0,False)
        if all((ok,uok,pok,rok)):self._member_action(view,lambda:self.members.create_user(oid,name,username,password,role=role),reload)
    def _change_role(self,view,oid,uid,reload):
        role,ok=QInputDialog.getItem(view,"Alterar papel","Novo papel:",["VIEWER","EDITOR","ADMIN","OWNER"],0,False)
        if ok:self._member_action(view,lambda:self.members.change_role(oid,uid,role),reload)
    def _transfer(self,view,oid,uid,reload):
        password,ok=QInputDialog.getText(view,"Transferir propriedade","Confirme sua senha atual:",QLineEdit.EchoMode.Password)
        if ok:self._member_action(view,lambda:self.members.transfer_ownership(oid,uid,password),reload)
    @staticmethod
    def _member_action(view,action,reload):
        try:action(); reload()
        except Exception as exc:QMessageBox.warning(view,"Usuários e permissões",str(exc))
    def show_sessions(self):
        sessions=self.profile.active_sessions(); text="\n".join(f"{row['device_name']} — {row['created_at']}" for row in sessions) or "Nenhuma sessão ativa."; result=QMessageBox.question(self.main_view,"Sessões",text+"\n\nEncerrar as outras sessões?")
        if result==QMessageBox.StandardButton.Yes:self.profile.revoke_other_sessions()

    def configure_provider(self):
        try:
            if not self.auth.session_context.has_permission("cloud.configure_provider"):
                raise PermissionError(
                    "Somente proprietários e administradores da organização podem configurar provedores OAuth."
                )
            CloudApiSettingsDialog(
                CloudOAuthConfigService(self.auth.database),
                self.main_view,
            ).exec()
            if self.app_controller.document_controller:
                self.app_controller.document_controller.activate()
        except Exception as exc:
            QMessageBox.warning(self.main_view,"Configurar provedor",str(exc))

    def create_backup(self):
        if self._backup_worker and self._backup_worker.isRunning():
            QMessageBox.information(
                self.main_view, "Backup", "Já existe um backup em andamento."
            )
            return
        if not self.auth.session_context.is_system_admin():
            QMessageBox.warning(
                self.main_view,
                "Backup",
                "Somente o administrador do sistema pode criar um backup completo.",
            )
            return
        answer = QMessageBox.question(
            self.main_view,
            "Criar backup completo?",
            "Deseja criar agora um backup criptografado completo do SmartFile?\n\n"
            "Serão incluídos o banco, documentos e avatares de todas as organizações. "
            "Tokens, credenciais, logs e arquivos temporários não serão incluídos.\n\n"
            "A restauração integrada ainda não está disponível; a recuperação exige assistência técnica.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        password, ok = QInputDialog.getText(self.main_view, "Senha do backup", "Crie uma senha de pelo menos 12 caracteres e guarde-a em local seguro. Sem ela o backup não poderá ser recuperado:", QLineEdit.EchoMode.Password)
        if not ok:
            return
        if len(password) < 12:
            QMessageBox.warning(self.main_view, "Senha do backup", "A senha deve conter pelo menos 12 caracteres.")
            return
        confirmation, ok = QInputDialog.getText(self.main_view, "Senha do backup", "Confirme a senha:", QLineEdit.EchoMode.Password)
        if not ok:
            return
        if password != confirmation:
            QMessageBox.warning(self.main_view, "Senha do backup", "As senhas não coincidem.")
            return
        default_name = f"smartfile_backup_{datetime.now():%Y%m%d_%H%M%S}.sfb"
        default_path = self.auth.database.paths.backups / default_name
        destination, _ = QFileDialog.getSaveFileName(
            self.main_view,
            "Salvar backup criptografado",
            str(default_path),
            "Backup SmartFile (*.sfb)",
        )
        if not destination:
            return
        if not destination.lower().endswith(".sfb"):
            destination += ".sfb"
        service = BackupService(self.auth.database, self.auth.session_context)
        worker = BackupWorker(service, destination, self.main_view, password=password)
        self._backup_worker = worker
        worker.progress.connect(
            lambda _value, message: self.main_view.status.showMessage(message)
        )
        worker.succeeded.connect(self._backup_succeeded)
        worker.failed.connect(self._backup_failed)
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(self._backup_finished)
        self.menu.backup_action.setEnabled(False)
        worker.start()

    def _backup_succeeded(self, result):
        QMessageBox.information(
            self.main_view,
            "Backup concluído",
            f"Backup criado com sucesso em:\n{result.output_path}\n\n"
            f"Arquivos: {result.file_count}\nSHA-256: {result.sha256}",
        )

    def _backup_failed(self, message):
        if self._restore_preparing:
            self._restore_preparing = False
            self.main_view.setEnabled(True)
        QMessageBox.warning(self.main_view, "Erro no backup", message)

    def _backup_finished(self):
        if self._restore_preparing:
            self._restore_preparing = False
            self.main_view.setEnabled(True)
        self.main_view.status.showMessage("Pronto")
        self.menu.backup_action.setEnabled(True)
        self.menu.restore_action.setEnabled(True)
        self._backup_worker = None

    def delete_account(self):
        dialog=DeleteAccountDialog(self.main_view)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:
            if not self.main_view.confirm_exit():return
            password,confirmation=dialog.values(); self.auth.delete_current_account(password,confirmation)
            QMessageBox.information(self.main_view,"Conta excluída","Sua conta foi excluída e todas as sessões foram encerradas.")
            self.logout_callback()
        except Exception as exc:
            QMessageBox.warning(self.main_view,"Excluir minha conta",str(exc))
