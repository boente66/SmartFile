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
    assert preferences.save(user_id, "smartfile", "green") == {
        "theme": "smartfile", "accent_color": "green"
    }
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
        dark = app.styleSheet()
        assert dark != light
        assert app.property("smartfileTheme") == "dark"
        assert "QScrollBar::handle:vertical:hover" in dark
        assert "QScrollBar::handle:horizontal:pressed" in dark
        assert ThemeManager.tokens_for("dark", "green")["surface_alt"] in dark
        manager.deleteLater()
    finally:
        app.setStyleSheet(app_stylesheet)
        app.setProperty("smartfileTheme", app_theme)
        app.setProperty("smartfileAccent", app_accent)
        database.close()


def test_semantic_palette_tokens_drive_shared_controls():
    light = ThemeManager.tokens_for("light", "violet")
    dark = ThemeManager.tokens_for("dark", "violet")
    smartfile = ThemeManager.tokens_for("smartfile", "green")
    assert light["window"] != dark["window"]
    assert light["accent"] == dark["accent"] == "#7c3aed"
    assert smartfile["window"] != dark["window"]
    assert smartfile["accent"] == "#159447"
    rules = ThemeManager._semantic_stylesheet(dark)
    assert "QLineEdit:focus" in rules
    assert "QTableView, QTableWidget" in rules
    assert "QPushButton:checked" in rules


def test_light_theme_uses_dark_buttons_with_readable_white_labels():
    light = ThemeManager.tokens_for("light", "violet")
    assert light["button"] == "#263445"
    assert light["button_text"] == "#ffffff"
    assert light["button_checked"] == "#7c3aed"
    assert light["button_disabled"] == "#64748b"

    transformed = ThemeManager._transform(
        "QPushButton { background: #ffffff; color: #172033; }"
        "QPushButton:hover { background: #eeeeee; color: #172033; }"
        "QPushButton:disabled { background: #eeeeee; color: #777777; }"
        "QPushButton#authPrimary { background: #1f9d4d; color: #ffffff; }",
        "light",
    )
    assert "QPushButton {background: #263445; color: #ffffff" in transformed
    assert "QPushButton:hover {background: #3b4d63; color: #ffffff" in transformed
    assert "QPushButton:disabled {background: #64748b; color: #e2e8f0" in transformed
    assert "QPushButton#authPrimary {background: #1f9d4d; color: #ffffff" in transformed


def test_light_theme_keeps_transparent_toolbar_buttons_readable():
    transformed = ThemeManager._transform(
        "QPushButton#capturePdfAction { background: transparent; color: #e5e7eb; }"
        "QPushButton#capturePdfAction:hover { background: #27323d; color: #ffffff; }"
        "QPushButton#authLinkButton { background: transparent; color: #2563eb; }",
        "light",
    )
    assert "QPushButton#capturePdfAction {background: transparent; color: #172033" in transformed
    assert "QPushButton#capturePdfAction:hover {background: #3b4d63; color: #ffffff" in transformed
    assert "QPushButton#authLinkButton {background: transparent; color: #2563eb" in transformed


def test_login_theme_keeps_brand_panel_and_adapts_card_and_typography():
    light = ThemeManager._semantic_stylesheet(ThemeManager.tokens_for("light", "green"))
    dark = ThemeManager._semantic_stylesheet(ThemeManager.tokens_for("dark", "violet"))
    assert "QWidget#authBrandPanel QLabel { color: #ffffff; }" in light
    assert "QWidget#authBrandPanel QLabel { color: #ffffff; }" in dark
    assert "QWidget#authCard { background: #ffffff; color: #172033" in light
    assert "QWidget#authCard { background: #1b2430; color: #e7edf5" in dark
    assert "QLabel#authBrandLogo { color: #ffffff; font-size: 34px" in light
    assert "QPushButton#authPrimary { background: #159447; color: #ffffff" in light
    assert "QPushButton#authPrimary { background: #7c3aed; color: #ffffff" in dark
