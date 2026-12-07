from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication

from app.auth.session_context import SessionContext
from app.models.organization_features import OrganizationFeatureCatalog
from app.views.settings_center import SettingsCenter


def context(usage, permissions):
    return SessionContext(current_user=SimpleNamespace(display_name='Ana', is_superuser=False),
                          session_id=1, active_organization=SimpleNamespace(id=1, name='Espaço', usage_type=usage),
                          permissions=set(permissions))


def labels(view):
    return [view.categories.item(i).text() for i in range(view.categories.count())]


def test_settings_visibility_and_actions():
    app = QApplication.instance() or QApplication([])
    features = OrganizationFeatureCatalog().for_profile('BUSINESS')
    called = []
    viewer = SettingsCenter(context('ORGANIZATION', {'profile.view', 'profile.update'}), features, {'profile': lambda: called.append(1)})
    assert 'Organização' not in labels(viewer)
    assert 'Colaboradores' not in labels(viewer)
    viewer.show(); app.processEvents()
    viewer.pages.currentWidget().findChildren(__import__('PyQt6.QtWidgets', fromlist=['QPushButton']).QPushButton)[0].click()
    assert called == [1]
    viewer.close()
    owner = SettingsCenter(context('ORGANIZATION', {'*'}), features, {})
    assert {'Organização', 'Colaboradores', 'Permissões', 'Auditoria e histórico'} <= set(labels(owner))
    personal = SettingsCenter(context('INDIVIDUAL', {'*'}), features, {})
    assert not {'Organização', 'Colaboradores', 'Permissões', 'Auditoria e histórico'} & set(labels(personal))


@pytest.mark.parametrize('size', [(1024, 768), (1366, 768), (1920, 1080)])
def test_settings_navigation_at_screen_sizes(size):
    app = QApplication.instance() or QApplication([])
    features = OrganizationFeatureCatalog().for_profile('BUSINESS')
    view = SettingsCenter(context('ORGANIZATION', {'*'}), features, {})
    view.resize(*size); view.show(); app.processEvents()
    for index in range(view.categories.count()):
        view.categories.setCurrentRow(index); app.processEvents()
        assert view.pages.currentIndex() == index
        assert view.pages.currentWidget().width() > 0
    view.close()


def test_account_displays_refreshes_profile_and_opens_existing_actions(tmp_path):
    from PyQt6.QtGui import QColor, QPixmap
    from PyQt6.QtWidgets import QPushButton

    app = QApplication.instance() or QApplication([])
    session = context('INDIVIDUAL', {'profile.view', 'profile.update', 'session.view'})
    session.current_user = SimpleNamespace(display_name='Ana Silva', username='ana', email=None,
                                           phone='123', avatar_path=None, avatar_initials='AS', is_superuser=False)
    image_path = tmp_path / 'avatar.png'
    image = QPixmap(80, 80); image.fill(QColor('green')); assert image.save(str(image_path))
    called = []
    def edit():
        called.append('profile')
        session.current_user = SimpleNamespace(display_name='Ana Souza', username='ana', email='ana@example.com',
                                               phone=None, avatar_path=str(image_path), avatar_initials='AS', is_superuser=False)
    actions = {'profile': edit, **{key: lambda _checked=False, key=key: called.append(key) for key in ('password', 'recovery', 'sessions')}}
    view = SettingsCenter(session, OrganizationFeatureCatalog().for_profile('PERSONAL'), actions)
    view.show(); app.processEvents()
    assert {key: label.text() for key, label in view.account_values.items()} == {
        'display_name': 'Ana Silva', 'username': 'ana', 'email': 'Não informado', 'phone': '123'}
    assert view.account_avatar.text() == 'AS'
    view.findChild(QPushButton, 'settingsAccount_profile').click()
    assert view.account_values['display_name'].text() == 'Ana Souza'
    assert view.account_values['email'].text() == 'ana@example.com'
    assert view.account_values['phone'].text() == 'Não informado'
    assert not view.account_avatar.pixmap().isNull()
    for key in ('password', 'recovery', 'sessions'):
        view.findChild(QPushButton, 'settingsAccount_' + key).click()
    assert called == ['profile', 'password', 'recovery', 'sessions']
    view.close()


def test_account_respects_profile_and_session_permissions():
    from PyQt6.QtWidgets import QPushButton

    app = QApplication.instance() or QApplication([])
    view = SettingsCenter(context('INDIVIDUAL', {'profile.view'}),
                          OrganizationFeatureCatalog().for_profile('PERSONAL'),
                          {key: lambda: None for key in ('profile', 'password', 'recovery', 'sessions')})
    assert view.findChild(QPushButton, 'settingsAccount_profile') is None
    assert view.findChild(QPushButton, 'settingsAccount_sessions') is None
    assert view.findChild(QPushButton, 'settingsAccount_password') is not None
    assert view.findChild(QPushButton, 'settingsAccount_recovery') is not None
    view.close(); app.processEvents()
