import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialogButtonBox, QSplitter

from app.database.database import Database
from app.services.document_pattern_service import DocumentPatternService
from app.services.document_service import DocumentService
from app.views.document_code_dialog import DocumentCodeDialog
from app.views.document_pattern_admin_dialog import DocumentPatternAdminDialog
from app.views.document_studio_dialog import DocumentStudioDialog

_APP = QApplication.instance() or QApplication([])


def test_pattern_admin_dialog_publishes_and_deactivates(tmp_path):
    db = Database(str(tmp_path / "pattern-ui.db"))
    organization = db.fetch_one("SELECT id,name FROM organizations WHERE is_default=1")
    folder_id = db.connect().execute("INSERT INTO folders(organization_id,name,created_at,updated_at,status) VALUES (?,?,?,?, 'ACTIVE')",
                                     (organization["id"],"Recursos Humanos","now","now")).lastrowid
    service = DocumentPatternService(db)
    dialog = DocumentPatternAdminDialog(service, [type("Organization",(),dict(id=organization["id"],name=organization["name"]))()])
    dialog.pattern_key.setText("hr.sample")
    dialog.definition.setPlainText('{"folder_id": %d, "fields": [{"key": "employee", "label": "Matrícula", "type": "integer"}]}' % folder_id)
    dialog.publish_button.click()
    assert "publicada" in dialog.status.text()
    assert dialog.history.rowCount() == 1
    dialog.history.selectRow(0)
    dialog.deactivate_button.click()
    assert dialog.history.item(0, 2).text() == "INACTIVE"
    dialog.close(); db.close(); _APP.processEvents()


def test_document_code_dialog_is_readonly_and_invalidates_changes(tmp_path):
    db = Database(str(tmp_path / "code-ui.db"))
    organization = db.fetch_one("SELECT id,name FROM organizations WHERE is_default=1")
    folder_id = db.connect().execute("INSERT INTO folders(organization_id,name,created_at,updated_at,status) VALUES (?,?,?,?, 'ACTIVE')",
                                     (organization["id"],"GED RH","now","now")).lastrowid
    service = DocumentPatternService(db)
    service.publish(organization["id"],"hr.code",{"folder_id":folder_id,"fields":[
        {"key":"employee","label":"Matrícula","type":"integer"}]})
    organization_model = type("Organization",(),dict(id=organization["id"],name=organization["name"]))()
    dialog = DocumentCodeDialog(service,[organization_model])
    dialog.code.setText("1024")
    dialog.interpret_button.click()
    assert dialog.buttons.button(QDialogButtonBox.StandardButton.Save).isEnabled()
    assert dialog.matched_pattern.text() == "hr.code — v1 (publicado)"
    assert dialog.matched_pattern.isReadOnly()
    assert dialog.table.item(0, 0).text() == "Matrícula"
    assert not dialog.table.item(0, 1).flags() & Qt.ItemFlag.ItemIsEditable
    dialog.code.setText("not-a-number")
    assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Save).isEnabled()
    dialog.close(); db.close(); _APP.processEvents()


def test_document_studio_binds_folder_saves_tests_and_publishes(tmp_path):
    import json

    db = Database(str(tmp_path / "studio-ui.db"))
    organization = db.fetch_one("SELECT id,name FROM organizations WHERE is_default=1")
    folder_id = db.connect().execute(
        "INSERT INTO folders(organization_id,name,created_at,updated_at,status) VALUES (?,?,?,?, 'ACTIVE')",
        (organization["id"], "Destino Studio", "now", "now"),
    ).lastrowid
    pattern_service = DocumentPatternService(db)
    document_service = DocumentService(database=db)
    organization_model = type("Organization", (), dict(id=organization["id"], name=organization["name"]))()
    dialog = DocumentStudioDialog(pattern_service, document_service, [organization_model])
    assert dialog.minimumWidth() <= 800
    assert dialog.findChild(QSplitter, "studioWorkbench").childrenCollapsible()
    dialog.show(); _APP.processEvents()
    folder_item = dialog.tree.topLevelItem(0).child(0).child(0)
    assert folder_item.data(0, dialog.FOLDER_ROLE) == folder_id
    QTest.mouseClick(dialog.tree.viewport(), Qt.MouseButton.LeftButton,
                     pos=dialog.tree.visualItemRect(folder_item).center())
    _APP.processEvents()
    assert dialog.selected_folder_id == folder_id

    dialog.pattern_key.setText("studio.employee")
    definition = {"name": "Matrícula", "version": 1, "separator": "_",
                  "fields": [{"name": "employee", "type": "int"}],
                  "classification": ["employee"], "validation": []}
    dialog.definition.setPlainText(json.dumps(definition))
    assert not dialog.publish_button.isEnabled()
    dialog.save_button.click()
    assert dialog.draft_id is not None
    draft_item = dialog.tree.topLevelItem(0).child(1).child(0)
    assert draft_item.data(0, dialog.DRAFT_ROLE) == dialog.draft_id
    dialog.pattern_key.setText("temporary.name")
    QTest.mouseClick(dialog.tree.viewport(), Qt.MouseButton.LeftButton,
                     pos=dialog.tree.visualItemRect(draft_item).center())
    assert dialog.pattern_key.text() == "studio.employee"
    dialog._bind_folder(folder_id)
    def configure_binding():
        binding_dialog = _APP.activeModalWidget()
        binding_dialog.indexes.setPlainText('{"employee": 1024}')
        binding_dialog.destination.setChecked(True)
        binding_dialog.accept()
    QTimer.singleShot(0, configure_binding)
    dialog.configure_indexes_button.click()
    assert dialog.bindings[str(folder_id)]["destination"]
    dialog.code.setText("1024"); dialog.run_test_button.click()
    assert dialog.result_fields.rowCount() == 0  # classification index is shown in its dedicated table
    assert dialog.result_indices_table.rowCount() == 1
    assert dialog.result_indices_table.item(0, 1).text() == "1024"
    assert dialog.result_destination.text().endswith(f"(ID: {folder_id})")
    dialog.validate_button.click()
    assert "Padrão válido" in dialog.status.text()
    assert dialog.publish_button.isEnabled()
    changed = definition | {"version": 2}
    dialog.definition.setPlainText(json.dumps(changed))
    assert not dialog.publish_button.isEnabled()
    dialog.definition.setPlainText(json.dumps(definition))
    dialog.validate_button.click()
    dialog.publish_button.click()
    assert pattern_service.history(organization["id"], "studio.employee")[0]["status"] == "ACTIVE"
    dialog.close(); db.close(); _APP.processEvents()
