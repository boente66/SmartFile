import os
from pathlib import Path
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLineEdit, QPushButton, QWidget

from app.controllers.app_controller import AppController
from app.controllers.auth_controller import AuthController
from app.database.database import Database
from app.models.registration_request import RegistrationRequest
from app.views.first_user_setup_view import FirstUserSetupView
from app.views.login_view import LoginView
from app.views.main_view import MainView
from app.views.account_menu import AccountMenu
from app.views.delete_account_dialog import DeleteAccountDialog
from app.views.password_recovery_dialog import PasswordRecoveryDialog
from app.views.recovery_codes_dialog import RecoveryCodesDialog

_APPLICATION = None


def _app():
    global _APPLICATION
    _APPLICATION = QApplication.instance() or QApplication([])
    return _APPLICATION


def _request():
    return RegistrationRequest(
        display_name="Pessoa", username="pessoa", email="pessoa@example.com",
        phone=None, password="senha-segura", password_confirmation="senha-segura",
        template_code="PERSONAL",
    )


def test_login_and_setup_password_fields_are_protected():
    _app(); login = LoginView(); setup = FirstUserSetupView()
    assert login.findChild(QPushButton, "authPrimary") is not None
    assert login.findChild(QLineEdit) is not None
    assert login.findChild(QWidget, "corporateIdentityHeader") is None
    assert login.password_edit.echoMode() == QLineEdit.EchoMode.Password
    assert setup.password.echoMode() == QLineEdit.EchoMode.Password
    assert setup.confirmation.echoMode() == QLineEdit.EchoMode.Password
    assert setup.templates.checkedButton().property("templateCode") == "PERSONAL"
    login.close(); setup.close()


def test_login_exposes_local_registration_and_registration_can_return():
    app = _app(); login = LoginView(allow_registration=True)
    requested = []
    login.create_account_requested.connect(lambda: requested.append(True))
    create_button = next(
        button for button in login.findChildren(QPushButton)
        if button.text() == "Criar conta"
    )
    create_button.click(); app.processEvents()
    assert requested == [True]

    setup = FirstUserSetupView(first_user=False)
    returned = []; setup.back_requested.connect(lambda: returned.append(True))
    back_button = next(
        button for button in setup.findChildren(QPushButton)
        if button.text() == "Voltar ao login"
    )
    back_button.click(); app.processEvents()
    assert returned == [True]
    login.close(); setup.close()


def test_login_exposes_password_recovery_and_protects_sensitive_fields():
    app = _app()
    login = LoginView()
    requested = []
    login.recovery_requested.connect(lambda: requested.append(True))
    button = next(
        item
        for item in login.findChildren(QPushButton)
        if item.text() == "Esqueci minha senha"
    )
    button.click()
    app.processEvents()
    assert requested == [True]

    dialog = PasswordRecoveryDialog("pessoa")
    assert dialog.code.echoMode() == QLineEdit.EchoMode.Password
    assert dialog.new_password.echoMode() == QLineEdit.EchoMode.Password
    assert dialog.confirmation.echoMode() == QLineEdit.EchoMode.Password
    dialog.code.setText("SF-ABCD-EFGH-JKLM-NPQR")
    dialog.new_password.setText("nova-senha-123")
    dialog.confirmation.setText("nova-senha-123")
    assert dialog.values() == (
        "pessoa", "SF-ABCD-EFGH-JKLM-NPQR", "nova-senha-123", "nova-senha-123"
    )
    dialog.close()
    login.close()


def test_registration_completion_displays_new_recovery_codes_once():
    _app()
    wizard = FirstUserSetupView()
    wizard.display_name.setText("Pessoa Teste")
    wizard.username.setText("pessoa")
    wizard.password.setText("senha-segura")
    wizard.confirmation.setText("senha-segura")
    wizard.show_completion(("SF-ABCD-EFGH-JKLM-NPQR", "SF-RQPN-MLKJ-HGFE-DCBA"))
    assert "SF-ABCD-EFGH-JKLM-NPQR" in wizard.completion.text()
    assert "uso único" in wizard.completion.text()

    codes = RecoveryCodesDialog(("SF-ABCD-EFGH-JKLM-NPQR",))
    assert "SF-ABCD-EFGH-JKLM-NPQR" in codes.codes.toPlainText()
    codes.close()
    wizard.close()


def test_auth_controller_opens_additional_registration_from_login(tmp_path: Path):
    app = _app(); database = Database(str(tmp_path / "smartfile.db"))
    controller = AuthController(app, database)
    controller.service.register_first_user(_request()); controller.service.logout()
    controller.start(); app.processEvents()
    assert isinstance(controller.auth_view, LoginView)
    controller.auth_view.create_account_requested.emit(); app.processEvents()
    assert isinstance(controller.auth_view, FirstUserSetupView)
    assert controller.auth_view.first_user is False
    controller.auth_view.close()


def test_main_view_is_not_created_before_authentication(tmp_path: Path):
    app = _app(); controller = AuthController(app, Database(str(tmp_path / "smartfile.db")))
    controller.start(); app.processEvents()
    assert isinstance(controller.auth_view, FirstUserSetupView)
    assert controller.main_view is None
    assert controller.session_context.is_authenticated() is False
    controller.auth_view.close()


def test_successful_first_setup_reaches_protected_application_callback(tmp_path: Path):
    app = _app(); controller = AuthController(app, Database(str(tmp_path / "smartfile.db")))
    opened = []
    controller._open_application = lambda: opened.append(controller.session_context.is_authenticated())
    controller.start(); controller._register(_request())
    assert controller.auth_view.stack.currentIndex() == 3
    controller.auth_view.enter_requested.emit()
    assert opened == [True]
    controller.auth_view.close()


def test_authenticated_app_keeps_existing_modules_registered(tmp_path: Path):
    app = _app(); database = Database(str(tmp_path / "smartfile.db"))
    auth = AuthController(app, database); auth.service.register_first_user(_request())
    main = MainView(); controller = AppController(main, auth.session_context, database); controller.start()
    assert {"documents", "converter", "pdf", "pdf_viewer", "scanner"} <= set(main.workspace.list_views())
    assert controller.document_controller.service.database is database
    assert controller.document_request_controller is not None
    assert controller.transport_controller is not None
    assert controller.transport_coordinator is not None
    assert controller.organization_settings_controller is not None
    controller.shutdown()
    main.close()


def test_main_view_shows_non_modal_welcome_with_account_name():
    app = _app()
    main = MainView()
    main.resize(1000, 700)
    main.show()
    main.show_welcome_notification("Leonardo Gabriel Boente", "Empresa ABC")
    app.processEvents()

    toast = main._welcome_toast
    assert toast is not None
    assert toast.isVisible()
    assert toast.title_label.text() == "Bem-vindo, Leonardo!"
    assert toast.message_label.text() == "Organização ativa: Empresa ABC."
    assert toast.x() + toast.width() <= main.width()
    main.close()


def test_wizard_navigates_validates_and_builds_summary():
    app=_app(); wizard=FirstUserSetupView()
    wizard.next_step(); assert wizard.stack.currentIndex()==0 and wizard.error_label.text()
    wizard.display_name.setText("Pessoa Teste"); wizard.username.setText("pessoa"); wizard.password.setText("senha-segura"); wizard.confirmation.setText("senha-segura")
    wizard.next_step(); assert wizard.stack.currentIndex()==1
    wizard.organization_name.setText("Empresa ABC")
    wizard.next_step(); assert wizard.stack.currentIndex()==2
    wizard.templates.buttons()[2].setChecked(True)
    wizard.next_step(); assert wizard.stack.currentIndex()==3 and "Empresa ABC" in wizard.summary.text() and "OWNER" in wizard.summary.text()
    wizard.previous_step(); assert wizard.stack.currentIndex()==2
    wizard.close(); app.processEvents()


def test_registration_screen_follows_four_step_model():
    app=_app(); wizard=FirstUserSetupView()
    assert wizard.step_indicator.CAPTIONS == ("Dados pessoais","Tipo de utilização","Configuração","Resumo")
    assert wizard.avatar_preview.width() == wizard.avatar_preview.height() == 112
    assert wizard.top_back_button.text().endswith("Voltar ao login")
    assert wizard.next_button.text().startswith("Continuar")
    wizard.resize(940,650); wizard.show(); app.processEvents()
    assert wizard.scroll.verticalScrollBar().maximum() >= 0
    wizard.close()


def test_registration_usage_profile_and_template_are_independent():
    app=_app(); wizard=FirstUserSetupView()
    assert wizard.request().usage_type=='INDIVIDUAL'
    wizard.usage_group.buttons()[1].setChecked(True)
    wizard.templates.buttons()[3].setChecked(True)
    request=wizard.request()
    assert (request.usage_type,request.profile_code,request.template_code)==('ORGANIZATION','BUSINESS','EMPTY')
    wizard.usage_group.buttons()[0].setChecked(True)
    wizard.profile.setCurrentIndex(wizard.profile.findData('STUDENT'))
    request=wizard.request()
    assert (request.usage_type,request.profile_code,request.template_code)==('INDIVIDUAL','STUDENT','EMPTY')
    wizard.close(); app.processEvents()


@pytest.mark.parametrize('width,height',[(1024,768),(1366,768),(1920,1080)])
def test_registration_layout_fits_requested_sizes(width,height):
    app=_app(); wizard=FirstUserSetupView(); wizard.resize(width,height); wizard.show(); app.processEvents()
    for step in range(4):
        wizard.stack.setCurrentIndex(step); wizard._update_navigation(); app.processEvents()
        assert wizard.stack.width()<=wizard.scroll.viewport().width()
        assert wizard.scroll.verticalScrollBar().maximum()==0
    assert wizard.organization_name.text()=='Meu espaço pessoal'
    assert wizard.organization_color.currentText()=='Azul'
    assert wizard.request().organization_color=='#2563eb'
    assert wizard.request().organization_icon=='organization'
    wizard.usage_group.buttons()[1].setChecked(True)
    assert wizard.organization_name.text()=='Minha Organização'
    wizard.organization_name.setText('Nome personalizado')
    wizard.usage_group.buttons()[0].setChecked(True)
    assert wizard.organization_name.text()=='Nome personalizado'
    wizard.close(); app.processEvents()


def test_account_menu_hides_member_management_without_permission():
    _app(); menu=AccountMenu(); from app.auth.session_context import SessionContext
    context=SessionContext(); context.permissions={"organization.view","profile.view","session.view"}; menu.apply_permissions(context)
    assert menu.manage_organizations_action.isVisible(); assert menu.members_action.isVisible() is False
    assert menu.provider_settings_action.isVisible() is False
    assert menu.backup_action.isVisible() is False
    assert menu.delete_account_action.isVisible()


def test_provider_configuration_is_visible_only_with_administrative_permission():
    _app(); menu=AccountMenu(); from app.auth.session_context import SessionContext
    from app.models.user_model import UserModel
    context=SessionContext(); context.permissions={"cloud.view"}; context.current_user=UserModel(1,"comum",None,"Comum",None,True,False,None); menu.apply_permissions(context)
    assert not menu.provider_settings_action.isVisible()
    assert not menu.backup_action.isVisible()
    context.current_user=UserModel(2,"admin",None,"Admin",None,True,False,None); context.permissions.add("cloud.configure_provider"); menu.apply_permissions(context)
    assert menu.provider_settings_action.isVisible()
    assert not menu.backup_action.isVisible()


def test_delete_account_dialog_protects_password_and_requires_explicit_text():
    _app(); dialog=DeleteAccountDialog(); dialog.password.setText("segredo"); dialog.confirmation.setText("EXCLUIR")
    assert dialog.password.echoMode()==QLineEdit.EchoMode.Password
    assert dialog.values()==("segredo","EXCLUIR")
    dialog.close()
