import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.database.database import Database
from app.services.document_pattern_service import DocumentPatternService
from app.services.document_service import DocumentService


@pytest.fixture
def studio(tmp_path):
    db = Database(str(tmp_path / "studio.db"))
    org = db.fetch_one("SELECT id FROM organizations ORDER BY id LIMIT 1")
    if not org:
        now = "2026-01-01T00:00:00+00:00"
        cursor = db.connect().execute("INSERT INTO organizations(name,slug,created_at,updated_at,is_default,status) VALUES ('Org','org',?,?,1,'ACTIVE')", (now,now))
        org_id = cursor.lastrowid
    else:
        org_id = org["id"]
    cursor = db.connect().execute("INSERT INTO folders(organization_id,name,created_at,updated_at,status) VALUES (?,?,?,?, 'ACTIVE')", (org_id,"Recursos Humanos","now","now"))
    folder_id = cursor.lastrowid
    service = DocumentPatternService(db)
    yield service, db, org_id, folder_id
    db.close()


def spec(folder_id, *, unit_values=None):
    return {"folder_id": folder_id, "fields": [
        {"key":"unit","label":"Unidade","type":"enum","values":unit_values or ["65"],"display_values":{"65":"65 – São Paulo"}},
        {"key":"sector","label":"Setor","type":"enum","values":["RH"],"display_values":{"RH":"RH – Recursos Humanos"}},
        {"key":"kind","label":"Tipo documental","type":"enum","values":["4"]},
        {"key":"employee","label":"Matrícula","type":"integer"},
        {"key":"description","label":"Descrição","type":"text"},
        {"key":"admission","label":"Data de admissão","type":"date","date_role":"admission"},
        {"key":"termination","label":"Data de demissão","type":"date","date_role":"termination"},
    ]}


def test_publish_versions_and_interprets_dynamic_fields(studio):
    service, db, org, folder = studio
    first = service.publish(org,"hr.dismissal",spec(folder))
    assert first["version"] == 1
    result = service.interpret(org,"65_RH_4_1024_RESCISAO_01012024_01122026")
    assert result["folder_name"] == "Recursos Humanos"
    assert result["fields"][0]["value"] == "65 – São Paulo"
    assert result["fields"][-1]["value"] == "01/12/2026"
    service.publish(org,"hr.dismissal",spec(folder))
    assert [item["version"] for item in service.history(org,"hr.dismissal")] == [2,1]


def test_studio_drafts_round_trip_preview_and_reject_stale_revision(studio):
    service, _, org, folder = studio
    created = service.save_draft(org, "hr.dismissal", spec(folder))
    loaded = service.get_draft(org, created["id"])
    assert loaded["revision"] == 1
    assert loaded["definition"]["folder_id"] == folder
    result = service.preview_draft(
        org, "hr.dismissal", loaded["definition"],
        "65_RH_4_1024_RESCISAO_01012024_01122026")
    assert result["pattern_id"] is None
    assert result["folder_name"] == "Recursos Humanos"
    assert result["fields"][-1]["value"] == "01/12/2026"
    updated = service.save_draft(org, "hr.dismissal", spec(folder), draft_id=created["id"],
                                 expected_revision=loaded["revision"])
    assert updated["revision"] == 2
    with pytest.raises(RuntimeError, match="outra sessão"):
        service.save_draft(org, "hr.dismissal", spec(folder), draft_id=created["id"],
                           expected_revision=loaded["revision"])


@pytest.mark.parametrize("code", [
    "65_RH_4_1024_RESCISAO_02012024_01122023",
    "65_RH_4_1024_RESCISAO_32012024_01122026",
    "66_RH_4_1024_RESCISAO_01012024_01122026",
])
def test_rejects_invalid_dates_and_disallowed_values(studio, code):
    service, _, org, folder = studio
    service.publish(org,"hr.dismissal",spec(folder))
    with pytest.raises(ValueError):
        service.interpret(org,code)


def test_blocks_overlapping_active_pattern(studio):
    service, _, org, folder = studio
    service.publish(org,"hr.dismissal",spec(folder))
    with pytest.raises(ValueError, match="Conflito"):
        service.publish(org,"hr.other",spec(folder))


def test_overlap_check_uses_v2_emitted_part_order_and_types():
    legacy = {"name": "legacy", "version": 1, "separator": "_",
              "fields": [{"name": "day", "type": "date", "format": "ddMMyyyy"},
                         {"name": "number", "type": "int"}, {"name": "title", "type": "string"}],
              "classification": ["day"]}
    v2 = {"schema_version": 2, "name": "v2", "version": 1,
          "code_definition": {"separator": "_", "escape": "\\",
                              "parts": ["number", "day", "classification"]},
          "classification": ["area"],
          "fields": [{"key": "area", "type": "string"},
                     {"key": "number", "type": "int"},
                     {"key": "day", "type": "date", "format": "ddMMyyyy"}]}
    assert DocumentPatternService._definitions_may_overlap(v2, legacy)


def test_disjoint_allowed_values_do_not_conflict():
    left = {"fields": [{"key": "code", "type": "enum", "values": ["A"]}]}
    right = {"fields": [{"key": "code", "type": "enum", "values": ["B"]}]}
    assert not DocumentPatternService._definitions_may_overlap(left, right)


def test_index_inheritance_is_recorded_without_rewriting_code_metadata(studio):
    service, _, org, folder = studio
    definition = spec(folder)
    definition["indices"] = [
        {"key":"unit","field":"unit"},
        {"key":"department","field":"sector"},
        {"key":"department_scope","inherits":"department"},
    ]
    service.publish(org,"hr.dismissal",definition)
    result = service.interpret(org,"65_RH_4_1024_RESCISAO_01012024_01122026")
    assert result["indices"]["department_scope"] == "RH"
    assert result["index_origins"]["department_scope"] == "INHERITED"
    assert "department_scope" not in result["metadata"]


def test_inactive_pattern_is_not_resolved_and_history_keeps_definition(studio):
    service, db, org, folder = studio
    published = service.publish(org,"hr.dismissal",spec(folder))
    service.deactivate(org,published["id"])
    with pytest.raises(ValueError):
        service.interpret(org,"65_RH_4_1024_RESCISAO_01012024_01122026")
    record = service.history(org)[0]
    assert record["definition"]["folder_id"] == folder
    assert json.loads(record["definition_json"])["fields"][0]["key"] == "unit"


def test_document_persistence_and_backup_keep_classification_snapshot(studio, tmp_path):
    service, db, org, folder = studio
    definition = spec(folder)
    definition["naming"] = {"locale": "pt-BR", "template":
                            "{description:upper} {admission:date.short} {termination:date.short}"}
    published = service.publish(org,"hr.dismissal",definition)
    service.documents = DocumentService(database=db)
    source = tmp_path / "employee.txt"
    source.write_text("document body",encoding="utf-8")
    document = service.add_document(org,"65_RH_4_1024_RESCISAO_01012024_01122026",str(source),sync_cloud=False)
    assert document.name == "RESCISAO 01-01-2024 01-12-2026.txt"
    row = db.fetch_one("SELECT * FROM document_classifications WHERE document_id=?",(document.id,))
    assert row["original_code"] == "65_RH_4_1024_RESCISAO_01012024_01122026"
    assert row["pattern_id"] == published["id"] and row["pattern_version"] == 1
    assert json.loads(row["indices_json"])["employee"] == 1024
    assert json.loads(row["index_origins_json"])["employee"] == "DOCUMENT_CODE"
    naming = json.loads(row["metadata_json"])["_naming"]
    assert naming["locale"] == "pt-BR"
    assert naming["result"] == "RESCISAO 01-01-2024 01-12-2026"
    assert naming["masks"]["admission"] == {"input": "ddMMyyyy", "output": "date.short"}
    target = db.backup_to(tmp_path / "backup.sqlite")
    restored = Database(str(target))
    restored_row = restored.fetch_one("SELECT original_code,pattern_version FROM document_classifications WHERE document_id=?",(document.id,))
    assert restored_row["pattern_version"] == 1
    assert restored_row["original_code"] == row["original_code"]
    restored.close()


def test_concurrent_conflicting_publications_serialize(studio):
    service, _, org, folder = studio
    definitions = [("hr.first",spec(folder)),("hr.second",spec(folder))]
    def publish(item):
        try:
            service.publish(org,item[0],item[1])
            return "published"
        except ValueError as exc:
            assert "Conflito" in str(exc)
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(publish,definitions))
    assert sorted(results) == ["conflict","published"]


def test_active_patterns_are_isolated_by_organization(studio):
    service, db, org, folder = studio
    service.publish(org,"hr.dismissal",spec(folder))
    now = "2026-01-01T00:00:00+00:00"
    second_org = db.connect().execute("INSERT INTO organizations(name,slug,created_at,updated_at,is_default,status) VALUES ('Outra','outra',?,?,0,'ACTIVE')", (now,now)).lastrowid
    db.connect().execute("INSERT INTO folders(organization_id,name,created_at,updated_at,status) VALUES (?,?,?,?, 'ACTIVE')", (second_org,"Destino","now","now"))
    with pytest.raises(ValueError,match="não encontrado"):
        service.interpret(second_org,"65_RH_4_1024_RESCISAO_01012024_01122026")


def test_publication_requires_an_organization_administrator(studio):
    service, _, org, folder = studio
    class Context:
        current_user = type("User",(),{"id":1})()
        memberships = [type("Membership",(),{"organization_id":org,"user_id":1,
                                              "status":"ACTIVE","role":"EDITOR"})()]
        def is_authenticated(self): return True
        def is_system_admin(self): return False
        def require_organization_permission(self, *_): return None
    restricted = DocumentPatternService(service.database, Context())
    with pytest.raises(PermissionError,match="administradores"):
        restricted.publish(org,"hr.private",spec(folder))
    with pytest.raises(PermissionError,match="administradores"):
        restricted.save_draft(org,"hr.private",spec(folder))


def test_original_contract_publishes_and_routes_with_frozen_folder_bindings(studio):
    service, db, org, _ = studio
    examples = Path(__file__).resolve().parents[1] / "docs/studio/examples"
    definition = json.loads((examples / "rh.json").read_text(encoding="utf-8"))

    def folder(name, parent=None):
        return db.connect().execute(
            "INSERT INTO folders(organization_id,parent_id,name,created_at,updated_at,status) VALUES(?,?,?,?,?,'ACTIVE')",
            (org, parent, name, "now", "now"),
        ).lastrowid

    unit = folder("Unidade 65")
    department = folder("RH", unit)
    destination = folder("Rescisões", department)
    bindings = {
        str(unit): {"indexes": {"unidade": 65}, "destination": False, "inherit": True},
        str(department): {"indexes": {"setor": "RH"}, "destination": False, "inherit": True},
        str(destination): {"indexes": {"tipo_documental": 4}, "destination": True, "inherit": True},
    }

    published = service.publish(org, "rh.original", definition, bindings=bindings)
    result = service.interpret(org, "65_RH_4_1024_RESCISAO_01012024_01122026")

    assert result["pattern_id"] == published["id"]
    assert result["folder_id"] == destination
    assert result["metadata"] == {
        "matricula": "1024", "descricao": "RESCISAO",
        "data_admissao": "2024-01-01", "data_demissao": "2026-12-01",
    }
    assert result["index_origins"] == {
        "unidade": str(unit), "setor": str(department), "tipo_documental": str(destination),
    }
    stored = db.fetch_one(
        "SELECT bindings_json FROM document_pattern_bindings WHERE pattern_id=?", (published["id"],))
    assert json.loads(stored["bindings_json"])


def test_jsonc_draft_preserves_editor_source_after_reopen(studio):
    service, _, org, _ = studio
    source = '''{
      // Keep administrator notes in the editable draft.
      "schema_version": 2,
      "name": "Comentado", "version": 1,
      "code_definition": {"separator":"_", "escape":"\\\\", "parts":["classification","code"]},
      "classification": ["area"],
      "fields": [
        {"key":"area", "type":"string"}, /* classification value */
        {"key":"code", "type":"string"}
      ]
    }'''
    saved = service.save_draft(org, "commented", source)
    loaded = service.get_draft(org, saved["id"])
    assert loaded["pattern_source"] == source
    assert loaded["definition"]["schema_version"] == 2
    assert json.loads(service.database.fetch_one(
        "SELECT pattern_json FROM studio_drafts WHERE id=?", (saved["id"],))["pattern_json"]) == loaded["definition"]


def test_draft_rejects_non_finite_values_before_persistence(studio):
    service, db, org, _ = studio
    with pytest.raises(ValueError, match="JSON inválidos"):
        service.save_draft(org, "bad-nan", {"value": float("nan")})
    assert db.fetch_one("SELECT id FROM studio_drafts WHERE organization_id=?", (org,)) is None


def test_unsupported_schema_version_is_rejected_by_service(studio):
    service, _, org, _ = studio
    definition = {"schema_version": 3, "folder_id": 1,
                  "fields": [{"key": "x", "label": "X", "type": "text"}]}
    with pytest.raises(ValueError, match="schema_version não suportado"):
        service.validate_definition(definition)


def test_v2_escaped_code_import_uses_safe_title_and_preserves_snapshot(studio, tmp_path):
    service, db, org, folder = studio
    definition = {
        "schema_version": 2, "name": "Import", "version": 1,
        "code_definition": {"separator": "__", "escape": "\\", "parts": ["classification", "optional", "identifier"]},
        "classification": ["area"],
        "fields": [{"key": "area", "type": "string"},
                    {"key": "optional", "type": "string", "required": False},
                    {"key": "identifier", "type": "string"}],
    }
    bindings = {str(folder): {"indexes": {"area": "HR"}, "destination": True, "inherit": True}}
    service.publish(org, "v2.import", definition, bindings=bindings)
    service.documents = DocumentService(database=db)
    source = tmp_path / "source.txt"
    source.write_text("synthetic", encoding="utf-8")
    code = '["HR"]__\\e__a\\_b'
    document = service.add_document(org, code, str(source), sync_cloud=False)
    assert document.name.startswith("v2.import-") and "\\" not in document.name
    snapshot = db.fetch_one("SELECT original_code,pattern_version,metadata_json FROM document_classifications WHERE document_id=?",
                            (document.id,))
    assert snapshot["original_code"] == code and snapshot["pattern_version"] == 1
    assert json.loads(snapshot["metadata_json"]) == {"optional": None, "identifier": "a_b"}


def test_import_revalidation_failure_rolls_back_document_and_snapshot(studio, tmp_path, monkeypatch):
    service, db, org, folder = studio
    service.publish(org, "hr.dismissal", spec(folder))
    service.documents = DocumentService(database=db)
    source = tmp_path / "source.txt"
    source.write_text("synthetic", encoding="utf-8")
    original = service.interpret
    calls = {"count": 0}

    def fail_on_commit_revalidation(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 2:
            raise ValueError("O padrão mudou durante a inclusão.")
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "interpret", fail_on_commit_revalidation)
    with pytest.raises(ValueError, match="mudou durante a inclusão"):
        service.add_document(org, "65_RH_4_1024_RESCISAO_01012024_01122026", str(source),
                             sync_cloud=False)
    assert db.fetch_one("SELECT COUNT(*) AS n FROM documents")["n"] == 0
    assert db.fetch_one("SELECT COUNT(*) AS n FROM document_classifications")["n"] == 0


def test_v2_publishes_and_interprets_arbitrary_classification_depth(studio):
    service, db, org, _ = studio
    definition = {
        "schema_version": 2, "name": "General", "version": 1,
        "code_definition": {"separator":"_", "escape":"\\", "parts":["classification","identifier"]},
        "classification": ["region", "organization", "department", "kind"],
        "fields": [
            {"key":"region", "type":"string"}, {"key":"organization", "type":"string"},
            {"key":"department", "type":"string"}, {"key":"kind", "type":"string"},
            {"key":"identifier", "type":"string"},
        ],
    }
    def folder(name, parent=None):
        return db.connect().execute(
            "INSERT INTO folders(organization_id,parent_id,name,created_at,updated_at,status) VALUES(?,?,?,?,?,'ACTIVE')",
            (org,parent,name,"now","now")).lastrowid
    region = folder("Região")
    organization = folder("Organização", region)
    department = folder("Departamento", organization)
    destination = folder("Destino", department)
    bindings = {
        str(region): {"indexes":{"region":"N"},"destination":False,"inherit":True},
        str(organization): {"indexes":{"organization":"RH"},"destination":False,"inherit":True},
        str(department): {"indexes":{"department":"People"},"destination":False,"inherit":True},
        str(destination): {"indexes":{"kind":"Personnel"},"destination":True,"inherit":True},
    }
    published = service.publish(org,"general.v2",definition,bindings=bindings)
    code = '["N","RH","People","Personnel"]_001024'
    result = service.interpret(org,code)
    assert result["pattern_id"] == published["id"]
    assert result["folder_id"] == destination
    assert result["metadata"] == {"identifier":"001024"}
