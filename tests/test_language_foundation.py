from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QApplication, QWidget

from app.auth.session_context import SessionContext
from app.database.database import Database
from app.i18n.translator import LanguageManager
from app.services.user_preferences_service import UserPreferencesService


def test_language_preference_is_per_user_and_persistent(tmp_path):
    path = tmp_path / 'data.sqlite'
    database = Database(str(path))
    for username in ('ana', 'bia'):
        database.execute_query('''INSERT INTO users(username, display_name, password_hash, created_at, updated_at)
                                  VALUES (?, ?, 'hash', 'now', 'now')''', (username, username))
    context = SessionContext(current_user=SimpleNamespace(id=1), session_id=1)
    service = UserPreferencesService(database, context)
    assert service.language() == 'pt_BR'
    service.set_language('en')
    context.current_user = SimpleNamespace(id=2)
    assert service.language() == 'pt_BR'
    service.set_language('es')
    with pytest.raises(ValueError): service.set_language('de')
    database.close()
    database = Database(str(path))
    service = UserPreferencesService(database, context)
    assert service.language() == 'es'
    context.current_user = SimpleNamespace(id=1)
    assert service.language() == 'en'
    context.session_id = None
    with pytest.raises(PermissionError): service.set_language('es')
    database.close()


def test_qt_translator_changes_catalog_without_touching_user_content():
    app = QApplication.instance() or QApplication([])
    class Observer(QWidget):
        changes = 0
        def changeEvent(self, event):
            if event.type() == QEvent.Type.LanguageChange:
                self.changes += 1
            super().changeEvent(event)
    observer = Observer(); observer.show()
    manager = LanguageManager(app)
    manager.set_language('en')
    app.processEvents()
    assert observer.changes > 0
    assert QCoreApplication.translate('SettingsCenter', 'Minha conta') == 'My account'
    assert QCoreApplication.translate('SettingsCenter', 'Texto ainda não traduzido') == 'Texto ainda não traduzido'
    manager.set_language('es')
    assert QCoreApplication.translate('SettingsCenter', 'Minha conta') == 'Mi cuenta'
    manager.set_language('pt_BR')
    assert QCoreApplication.translate('SettingsCenter', 'Minha conta') == 'Minha conta'
    observer.close()


def test_preference_migration_preserves_existing_users(tmp_path):
    path = tmp_path / 'legacy.sqlite'
    database = Database(str(path))
    database.execute_query("INSERT INTO users(username, display_name, password_hash, created_at, updated_at) VALUES ('ana', 'Ana', 'hash', 'now', 'now')")
    database.execute_query('DROP TABLE user_preferences')
    database.execute_query('PRAGMA user_version=28')
    database.close()
    database = Database(str(path))
    assert database.fetch_one("SELECT display_name FROM users WHERE username='ana'")['display_name'] == 'Ana'
    context = SessionContext(current_user=SimpleNamespace(id=1), session_id=1)
    assert UserPreferencesService(database, context).language() == 'pt_BR'
    database.close()


def test_selector_updates_open_settings_and_sidebar_and_persists(tmp_path):
    from app.models.organization_features import OrganizationFeatureCatalog
    from app.views.settings_center import SettingsCenter
    from app.views.sidebar_view import SidebarView
    app = QApplication.instance() or QApplication([])
    database = Database(str(tmp_path / 'settings.sqlite'))
    database.execute_query("INSERT INTO users(username, display_name, password_hash, created_at, updated_at) VALUES ('ana', 'Ana', 'hash', 'now', 'now')")
    user = SimpleNamespace(id=1, display_name='Ana', is_superuser=False)
    context = SessionContext(current_user=user, session_id=1,
        active_organization=SimpleNamespace(id=1, usage_type='INDIVIDUAL'), permissions={'profile.view'})
    service = UserPreferencesService(database, context)
    manager = LanguageManager(app)
    sidebar = SidebarView(); sidebar.show()
    view = SettingsCenter(context, OrganizationFeatureCatalog().for_profile('PERSONAL'), {},
                          preferences=service, language=manager)
    view.show(); app.processEvents()
    view.language_selector.setCurrentIndex(view.language_selector.findData('en')); app.processEvents()
    assert service.language() == 'en'
    assert view.categories.item(0).text() == 'My account'
    assert sidebar._buttons['documents'].text() == 'Documents'
    assert view.account_values['display_name'].text() == 'Ana'
    view.language_selector.setCurrentIndex(view.language_selector.findData('es')); app.processEvents()
    assert view.categories.item(0).text() == 'Mi cuenta'
    manager.set_language('pt_BR'); view.close(); sidebar.close(); database.close()


def test_json_preferences_preserve_legacy_language_and_isolate_themes(tmp_path):
    import json
    db = Database(str(tmp_path / 'preferences.sqlite'))
    for username in ('ana', 'bia'):
        db.execute_query("INSERT INTO users(username, display_name, password_hash, created_at, updated_at) VALUES (?, ?, 'hash', 'now', 'now')", (username, username))
    db.execute_query("INSERT INTO user_preferences(user_id, language) VALUES (1, 'es')")
    context = SessionContext(current_user=SimpleNamespace(id=1), session_id=1)
    service = UserPreferencesService(db, context)
    assert service.language() == 'es'
    assert service.theme() == 'smartfile'
    service.set_theme('smartfile')
    stored = json.loads((tmp_path / 'user_preferences' / '1.json').read_text(encoding='utf-8'))
    assert stored == {'language': 'es', 'theme': 'smartfile'}
    service.set_language('en')
    assert service.theme() == 'smartfile'
    context.current_user = SimpleNamespace(id=2)
    assert service.language() == 'pt_BR'
    with pytest.raises(ValueError): service.set_theme('../../outra')
    context.session_id = None
    with pytest.raises(PermissionError): service.set_theme('smartfile')
    db.close()


def test_json_catalogs_and_theme_are_bundled_resources():
    from app.i18n.translator import load_catalog
    from app.themes.catalog import get_theme
    for language in ('pt_BR', 'en', 'es'):
        assert 'Minha conta' in load_catalog(language)['UI']
    assert get_theme('smartfile')['stylesheet'] == 'assets/style.qss'
    with pytest.raises(ValueError): load_catalog('../en')
    with pytest.raises(ValueError): get_theme('../smartfile')


def test_corrupt_or_missing_preferences_use_safe_defaults(tmp_path):
    db = Database(str(tmp_path / 'data.sqlite'))
    db.execute_query("INSERT INTO users(username, display_name, password_hash, created_at, updated_at) VALUES ('ana', 'Ana', 'hash', 'now', 'now')")
    ctx = SessionContext(current_user=SimpleNamespace(id=1), session_id=1)
    service = UserPreferencesService(db, ctx)
    path = tmp_path / 'user_preferences' / '1.json'; path.parent.mkdir()
    for content in ('{broken', '[]', '{"language": "unknown", "theme": "../../evil"}'):
        path.write_text(content)
        assert service.language() == 'pt_BR'
        assert service.theme() == 'smartfile'
    service.set_language('en')
    assert service.language() == 'en'
    db.close()


def test_theme_selector_applies_and_is_individual(tmp_path):
    from app.models.organization_features import OrganizationFeatureCatalog
    from app.views.settings_center import SettingsCenter
    from app.themes.catalog import apply_theme
    app = QApplication.instance() or QApplication([])
    db = Database(str(tmp_path / 'data.sqlite'))
    for username in ('ana', 'bia'):
        db.execute_query("INSERT INTO users(username, display_name, password_hash, created_at, updated_at) VALUES (?, ?, 'hash', 'now', 'now')", (username, username))
    ctx = SessionContext(current_user=SimpleNamespace(id=1, display_name='Ana', is_superuser=False), session_id=1,
        active_organization=SimpleNamespace(id=1, usage_type='INDIVIDUAL'), permissions={'profile.view'})
    prefs = UserPreferencesService(db, ctx)
    view = SettingsCenter(ctx, OrganizationFeatureCatalog().for_profile('PERSONAL'), {}, preferences=prefs, language=LanguageManager(app))
    view.show(); app.processEvents()
    view.theme_selector.setCurrentIndex(view.theme_selector.findData('dark')); app.processEvents()
    assert prefs.theme() == 'dark' and '#18231e' in app.styleSheet()
    view.theme_selector.setCurrentIndex(view.theme_selector.findData('light')); app.processEvents()
    assert prefs.theme() == 'light' and '#18231e' not in app.styleSheet()
    ctx.current_user = SimpleNamespace(id=2, display_name='Bia', is_superuser=False)
    assert prefs.theme() == 'smartfile' and prefs.language() == 'pt_BR'
    apply_theme(app, prefs.theme()); assert '#18231e' not in app.styleSheet()
    view.close(); db.close()
