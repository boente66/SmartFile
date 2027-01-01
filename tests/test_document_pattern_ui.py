import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QComboBox, QDialogButtonBox, QMessageBox, QSplitter, QInputDialog

from app.database.database import Database
from app.services.document_pattern_service import DocumentPatternService
from app.services.document_service import DocumentService
from app.views.document_code_dialog import DocumentCodeDialog
from app.views.document_pattern_admin_dialog import DocumentPatternAdminDialog
from app.views.document_studio_dialog import DocumentStudioDialog
from app.utils.document_pattern_template import initial_v2_jsonc
from app.utils.jsonc import loads_jsonc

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


def test_document_code_dialog_exposes_only_conventional_and_code_modes(tmp_path):
    db = Database(str(tmp_path / "friendly-form.db"))
    organization = db.fetch_one("SELECT id,name FROM organizations WHERE is_default=1")
    folder_id = db.connect().execute(
        "INSERT INTO folders(organization_id,name,created_at,updated_at,status) VALUES (?,?,?,?, 'ACTIVE')",
        (organization["id"], "Rescisões", "now", "now"),
    ).lastrowid
    service = DocumentPatternService(db)
    definition = {
        "name": "RH", "version": 1, "separator": "_",
        "fields": [
            {"name": "unidade", "type": "int", "allowed_values": [65, 70]},
            {"name": "matricula", "type": "string", "max_length": 20},
            {"name": "data", "type": "date", "format": "ddMMyyyy"},
        ],
        "classification": ["unidade"],
        "presentation": {
            "name": "Rescisão de colaborador",
            "document_title_template": "Rescisão - Matrícula {matricula}",
            "field_order": ["unidade", "matricula", "data"],
            "fields": {
                "unidade": {"label": "Unidade", "fixed_value": "65", "visible": False, "editable": False},
                "matricula": {"label": "Matrícula", "help_text": "Informe o identificador do colaborador."},
                "data": {"label": "Data de rescisão", "help_text": "Formato: ddMMyyyy."},
            },
        },
    }
    service.publish(organization["id"], "rh.rescisao", definition, bindings={
        str(folder_id): {"indexes": {"unidade": 65}, "destination": True, "inherit": True},
    })
    organization_model = type("Organization", (), dict(id=organization["id"], name=organization["name"]))()
    dialog = DocumentCodeDialog(service, [organization_model])

    assert dialog.mode.count() == 2
    assert [dialog.mode.itemData(index) for index in range(dialog.mode.count())] == ["manual", "automatic"]
    assert dialog.findChild(QComboBox, "documentFriendlyPattern") is None
    dialog.close(); db.close(); _APP.processEvents()


def test_smart_search_uses_original_code_and_configured_metadata(tmp_path):
    from app.repositories.document_repository import DocumentRepository

    db = Database(str(tmp_path / "searchable-classification.db"))
    organization = db.fetch_one("SELECT id FROM organizations WHERE is_default=1")
    source = tmp_path / "classified.txt"
    source.write_text("content")
    documents = DocumentService(database=db)
    document = documents.import_document(str(source), organization_id=organization["id"])
    pattern = db.connect().execute(
        "INSERT INTO document_patterns(organization_id,pattern_key,version,definition_json,definition_sha256,status,published_at) VALUES (?, 'search.test', 1, '{}', 'hash', 'ACTIVE', 'now')",
        (organization["id"],),
    ).lastrowid
    db.connect().execute(
        """INSERT INTO document_classifications(document_id,organization_id,original_code,pattern_id,
           pattern_version,indices_json,metadata_json,index_origins_json,destination_folder_id,created_at,
           searchable_fields_json) VALUES (?, ?, 'HR_8274', ?, 1, '{}', ?, '{}', 1, 'now', '[\"employee\"]')""",
        (document.id, organization["id"], pattern, '{"employee":"8274","secret":"private"}'),
    )
    repository = DocumentRepository(database=db)
    assert [item.id for item in repository.smart_search(["8274"], organization_id=organization["id"])] == [document.id]
    assert [item.id for item in repository.smart_search(["HR_8274"], organization_id=organization["id"])] == [document.id]
    assert repository.smart_search(["private"], organization_id=organization["id"]) == []
    db.close()


def test_document_studio_binds_folder_saves_tests_and_publishes(tmp_path, monkeypatch):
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
    assert "None" not in dialog.status.text()
    assert dialog.publish_button.isEnabled()
    changed = definition | {"version": 2}
    dialog.definition.setPlainText(json.dumps(changed))
    assert not dialog.publish_button.isEnabled()
    dialog.definition.setPlainText(json.dumps(definition))
    dialog.validate_button.click()
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.StandardButton.Yes)
    dialog.publish_button.click()
    assert pattern_service.history(organization["id"], "studio.employee")[0]["status"] == "ACTIVE"
    assert dialog.published_table.item(0, 2).text() == "Ativo"
    dialog.close(); db.close(); _APP.processEvents()


def test_document_studio_formats_compact_json_but_preserves_jsonc(tmp_path):
    db = Database(str(tmp_path / "studio-json-format.db"))
    organization = db.fetch_one("SELECT id,name FROM organizations WHERE is_default=1")
    service = DocumentPatternService(db)
    document_service = DocumentService(database=db)
    organization_model = type("Organization", (), dict(id=organization["id"], name=organization["name"]))()
    definition = {
        "classification": ["unidade", "setor", "tipo_documental"],
        "fields": [
            {"allowed_values": [65, 70], "name": "unidade", "type": "int"},
            {"allowed_values": ["RH"], "name": "setor", "type": "string"},
        ],
        "name": "Recursos Humanos", "separator": "_", "version": 1,
    }
    compact_source = '{"classification":["unidade","setor","tipo_documental"],"fields":[{"allowed_values":[65,70],"name":"unidade","type":"int"},{"allowed_values":["RH"],"name":"setor","type":"string"}],"name":"Recursos Humanos","separator":"_","version":1}'
    draft_id = service.save_draft(organization["id"], "rh.compact", compact_source)["id"]
    dialog = DocumentStudioDialog(service, document_service, [organization_model])
    dialog._load_draft(draft_id)
    formatted = dialog.definition.toPlainText()
    assert "\n" in formatted
    assert '  "classification": [' in formatted
    assert dialog._definition_from_editor() == definition

    jsonc_source = '{\n  // manter comentário\n  "name": "Recursos Humanos",\n  "version": 1\n}'
    jsonc_id = service.save_draft(organization["id"], "rh.jsonc", jsonc_source)["id"]
    dialog._load_draft(jsonc_id)
    assert dialog.definition.toPlainText() == jsonc_source
    dialog.close(); db.close(); _APP.processEvents()


def test_new_draft_uses_editable_v2_jsonc_template_and_cancel_is_side_effect_free(tmp_path, monkeypatch):
    db = Database(str(tmp_path / "studio-new-template.db"))
    organization = db.fetch_one("SELECT id,name FROM organizations WHERE is_default=1")
    service = DocumentPatternService(db)
    dialog = DocumentStudioDialog(
        service, DocumentService(database=db),
        [type("Organization", (), dict(id=organization["id"], name=organization["name"]))()],
    )

    expected = initial_v2_jsonc()
    assert dialog.definition.toPlainText() == expected
    assert loads_jsonc(expected)["code_definition"]["parts"] == []
    assert "//" in dialog.definition.toPlainText()
    assert db.fetch_one("SELECT COUNT(*) AS count FROM studio_drafts")["count"] == 0

    original_source = dialog.definition.toPlainText()
    monkeypatch.setattr(QInputDialog, "getText", lambda *_args, **_kwargs: ("", False))
    dialog.new_draft_button.click()
    assert db.fetch_one("SELECT COUNT(*) AS count FROM studio_drafts")["count"] == 0
    assert dialog.definition.toPlainText() == original_source

    monkeypatch.setattr(QInputDialog, "getText", lambda *_args, **_kwargs: ("general.pattern", True))
    dialog.new_draft_button.click()
    assert db.fetch_one("SELECT COUNT(*) AS count FROM studio_drafts")["count"] == 1
    saved = db.fetch_one("SELECT pattern_source FROM studio_drafts")
    assert saved["pattern_source"] == expected
    assert dialog.draft_id is not None
    dialog.validate_button.click()
    assert "code_definition.parts" in dialog.status.text()

    edited = expected.replace('"description": ""', '"description": "Definição editável"')
    dialog.definition.setPlainText(edited)
    dialog.save_button.click()
    assert db.fetch_one("SELECT pattern_source FROM studio_drafts")["pattern_source"] == edited
    assert service.history(organization["id"]) == []
    draft_id = dialog.draft_id
    dialog.close(); _APP.processEvents()

    reopened = DocumentStudioDialog(
        service, DocumentService(database=db),
        [type("Organization", (), dict(id=organization["id"], name=organization["name"]))()],
    )
    reopened._load_draft(draft_id)
    assert reopened.definition.toPlainText() == edited
    reopened.close(); db.close(); _APP.processEvents()


def test_document_studio_deactivate_selected_published_pattern(tmp_path):
    db = Database(str(tmp_path / "studio-deactivate.db"))
    organization = db.fetch_one("SELECT id,name FROM organizations WHERE is_default=1")
    folder_id = db.connect().execute(
        "INSERT INTO folders(organization_id,name,created_at,updated_at,status) VALUES (?,?,?,?, 'ACTIVE')",
        (organization["id"], "Destino Studio", "now", "now"),
    ).lastrowid
    service = DocumentPatternService(db)
    service.publish(organization["id"], "studio.deactivate", {
        "folder_id": folder_id,
        "fields": [{"key": "employee", "label": "Matrícula", "type": "integer"}],
    })
    organization_model = type("Organization", (), dict(id=organization["id"], name=organization["name"]))()
    dialog = DocumentStudioDialog(service, DocumentService(database=db), [organization_model])

    dialog.deactivate_button.click()
    assert dialog.published_status.text() == "Selecione um padrão publicado para desativar."
    assert dialog.published_table.rowCount() == 1

    dialog.published_table.selectRow(0)
    dialog.deactivate_button.click()
    assert dialog.published_table.rowCount() == 0
    assert service.history(organization["id"], "studio.deactivate")[0]["status"] == "INACTIVE"
    assert dialog.history_table.rowCount() == 1
    dialog.close(); db.close(); _APP.processEvents()
