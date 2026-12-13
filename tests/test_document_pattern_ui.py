import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialogButtonBox

from app.database.database import Database
from app.services.document_pattern_service import DocumentPatternService
from app.views.document_code_dialog import DocumentCodeDialog
from app.views.document_pattern_admin_dialog import DocumentPatternAdminDialog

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
    assert dialog.table.item(0, 0).text() == "Matrícula"
    assert not dialog.table.item(0, 1).flags() & Qt.ItemFlag.ItemIsEditable
    dialog.code.setText("not-a-number")
    assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Save).isEnabled()
    dialog.close(); db.close(); _APP.processEvents()
