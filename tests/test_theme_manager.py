from PyQt6.QtWidgets import QApplication

from app.database.database import Database
from app.services.theme_preference_service import ThemePreferenceService
from app.ui.theme_manager import ThemeManager


def _app():
    return QApplication.instance() or QApplication([])


def test_theme_preferences_persist_without_overwriting_language(tmp_path):
    database = Database(str(tmp_path / "themes.db"))
    user_id = database.execute_query(
        "INSERT INTO users(username,display_name,password_hash,created_at,updated_at) "
        "VALUES ('theme-user','Theme User','hash','now','now')"
    ).lastrowid
    database.execute_query(
        "INSERT INTO user_preferences(user_id,language) VALUES (?, 'en')", (user_id,)
    )

    preferences = ThemePreferenceService(database)
    assert preferences.save(user_id, "dark", "violet") == {
        "theme": "dark", "accent_color": "violet"
    }
    row = database.fetch_one(
        "SELECT language,theme,accent_color FROM user_preferences WHERE user_id=?",
        (user_id,),
    )
    assert tuple(row) == ("en", "dark", "violet")
    database.close()


def test_theme_manager_switches_global_stylesheet_immediately(tmp_path):
    app = _app()
    app_stylesheet = app.styleSheet()
    app_theme = app.property("smartfileTheme")
    app_accent = app.property("smartfileAccent")
    database = Database(str(tmp_path / "theme-manager.db"))
    user_id = database.execute_query(
        "INSERT INTO users(username,display_name,password_hash,created_at,updated_at) "
        "VALUES ('theme-owner','Theme Owner','hash','now','now')"
    ).lastrowid
    try:
        manager = ThemeManager(app, database)
        manager.load_for_user(user_id)
        original = app.styleSheet()

        manager.set_preferences("light", "violet")
        light = app.styleSheet()
        assert light != original
        assert app.property("smartfileTheme") == "light"
        assert app.property("smartfileAccent") == "#7c3aed"
        assert "QWidget#documentsView QPushButton#documentToolbarButton:checked" in light

        manager.set_preferences("dark", "green")
        assert app.styleSheet() != light
        assert app.property("smartfileTheme") == "dark"
        manager.deleteLater()
    finally:
        app.setStyleSheet(app_stylesheet)
        app.setProperty("smartfileTheme", app_theme)
        app.setProperty("smartfileAccent", app_accent)
        database.close()


def test_semantic_palette_tokens_drive_shared_controls():
    light = ThemeManager.tokens_for("light", "violet")
    dark = ThemeManager.tokens_for("dark", "violet")
    assert light["window"] != dark["window"]
    assert light["accent"] == dark["accent"] == "#7c3aed"
    rules = ThemeManager._semantic_stylesheet(dark)
    assert "QLineEdit:focus" in rules
    assert "QTableView, QTableWidget" in rules
    assert "QPushButton:checked" in rules
