import json
from types import SimpleNamespace

import pytest

from app.auth.session_context import SessionContext
from app.database.database import Database
from app.models.registration_request import RegistrationRequest
from app.services.auth_service import AuthService
from app.services.member_service import MemberService
from app.services.organization_admin_service import OrganizationAdminService
from app.services.studio_service import StudioService
from app.services.document_pattern_engine import PatternError


@pytest.fixture
def workspace(tmp_path):
    db = Database(str(tmp_path / "studio.db"))
    ctx = SessionContext()
    AuthService(db, ctx).register_first_user(RegistrationRequest(
        display_name="Admin", username="admin", password="senha-segura",
        password_confirmation="senha-segura", template_code="BUSINESS",
        organization_name="Empresa"))
    try:
        yield db, ctx
    finally:
        db.close()


def test_draft_save_revision_and_organization(workspace):
    db, ctx = workspace
    oid = ctx.active_organization.id
    studio = StudioService(db, ctx, oid)
    saved = studio.save("RH", "{", {})
    assert saved["revision"] == 1
    assert saved["pattern_json"] == "{"
    changed = studio.save("RH", "{}", {}, draft_id=saved["id"], revision=1)
    assert changed["revision"] == 2
    with pytest.raises(ValueError, match="desatualizado"):
        studio.save("RH", "{}", {}, draft_id=saved["id"], revision=1)
    assert studio.load(saved["id"])["revision"] == 2
    other = OrganizationAdminService(db, ctx).create("Outra", template="BUSINESS")
    with pytest.raises(PermissionError):
        StudioService(db, ctx, other.id).list_drafts()
    assert db.fetch_one("SELECT COUNT(*) FROM studio_drafts")[0] == 1


def test_binding_to_actual_folders_and_no_document_write(workspace):
    db, ctx = workspace
    oid = ctx.active_organization.id
    studio = StudioService(db, ctx, oid)
    def folder(name, parent=None):
        return db.execute_query(
            "INSERT INTO folders(organization_id,parent_id,name,created_at,updated_at) VALUES(?,?,?,?,?)",
            (oid, parent, name, "2026-12-10", "2026-12-10")).lastrowid
    root = folder("Minas Gerais")
    leaf = folder("RH", root)
    source = json.dumps({"name":"RH","version":1,"separator":"_",
        "fields":[{"name":"unidade","type":"int"},{"name":"setor","type":"string"}],
        "classification":["unidade","setor"]})
    bindings = {str(root): {"indexes":{"unidade":70},"inherit":True,"destination":False},
                str(leaf): {"indexes":{"setor":"RH"},"inherit":True,"destination":True}}
    before = db.fetch_one("SELECT COUNT(*) FROM documents")[0]
    assert studio.simulate(source, bindings, "70_RH").folder_id == str(leaf)
    assert studio.simulate(source, bindings, "70_RH").origins["unidade"] == str(root)
    assert db.fetch_one("SELECT COUNT(*) FROM documents")[0] == before
    with pytest.raises(PatternError):
        studio.save("Inválido", source, {"9999999": bindings[str(leaf)]})


def test_viewer_and_changed_session_denied(workspace):
    db, ctx = workspace
    oid = ctx.active_organization.id
    service = StudioService(db, ctx, oid)
    ctx.session_id += 1
    with pytest.raises(PermissionError):
        service.list_drafts()
    ctx.session_id -= 1
    ctx.current_user = SimpleNamespace(id=ctx.current_user.id, is_superuser=False)
    ctx.memberships[0].role = "VIEWER"
    db.connect().execute("UPDATE organization_members SET role='VIEWER' WHERE organization_id=? AND user_id=?",
                         (oid, ctx.current_user.id))
    ctx.permissions.clear()
    with pytest.raises(Exception):
        service.list_drafts()
