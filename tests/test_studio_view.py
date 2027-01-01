import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QPlainTextEdit, QSplitter

from app.database.database import Database
from app.services.document_pattern_service import DocumentPatternService
from app.services.document_service import DocumentService
from app.ui.theme_manager import ThemeManager
from app.utils.jsonc import loads_jsonc
from app.views.document_studio_dialog import DocumentStudioDialog
from app.views.studio_view import StudioView


def test_studio_view_name_resolves_to_the_single_line_numbered_workbench(tmp_path):
    assert StudioView is DocumentStudioDialog
    application = QApplication.instance() or QApplication([])
    db = Database(str(tmp_path / "studio-alias.db"))
    manager = ThemeManager(application, db)
    organization = db.fetch_one("SELECT id,name FROM organizations WHERE is_default=1")
    model = type("Organization", (), {"id": organization["id"], "name": organization["name"]})()
    dialog = StudioView(DocumentPatternService(db), DocumentService(database=db), [model])
    assert isinstance(dialog.definition, QPlainTextEdit)
    assert dialog.definition.number_width() > 0
    assert dialog.findChild(QSplitter, "studioWorkbench") is not None
    assert dialog.run_test_button.property("smartfileIconName") == "play"
    assert dialog.toolbar_test.property("smartfileIconName") == "play"
    for theme in ("light", "dark", "smartfile"):
        manager.theme = theme
        manager.apply()
        expected = ThemeManager.tokens_for(theme, manager.accent)
        assert dialog.definition._gutter_background.name() == expected["surface_alt"]
        assert dialog.definition._gutter_foreground.name() == expected["muted"]
    source = dialog.definition.toPlainText()
    definition = loads_jsonc(source)
    assert "//" in source
    assert definition["schema_version"] == 2
    assert definition["classification"] == []
    assert definition["fields"] == []
    assert definition["code_definition"] == {"separator": "_", "escape": "\\", "parts": []}
    dialog.definition.setPlainText(source.replace('"description": ""', '"description": "Editável"'))
    assert "//" in dialog.definition.toPlainText()
    dialog.close(); manager.deleteLater(); db.close(); application.processEvents()
