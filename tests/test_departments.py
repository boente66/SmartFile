import pytest
from types import SimpleNamespace
from app.auth.session_context import SessionContext
from app.database.database import Database
from app.models.registration_request import RegistrationRequest
from app.services.auth_service import AuthService
from app.services.department_service import DepartmentService
from app.services.member_service import MemberService
from app.services.organization_admin_service import OrganizationAdminService


def test_department_lifecycle_isolation_permissions_and_audit(tmp_path):
    db = Database(str(tmp_path / 'smartfile.db')); ctx = SessionContext(); auth = AuthService(db, ctx)
    auth.register_first_user(RegistrationRequest(display_name='Ana', username='ana', password='senha-segura',
        password_confirmation='senha-segura', template_code='BUSINESS', organization_name='Empresa'))
    oid = ctx.active_organization.id; members = MemberService(db, ctx)
    member, _ = members.create_user(oid, 'Bia', 'bia', 'senha-segura', role='VIEWER')
    service = DepartmentService(db, ctx)
    first = service.save(oid, 'Financeiro', member.id)
    second = service.save(oid, 'Jurídico')
    service.assign(oid, first, member.id)
    assert [row['id'] for row in service.list_members(oid, first)] == [member.id]
    service.assign(oid, second, member.id)
    assert not service.list_members(oid, first)
    assert [row['id'] for row in service.list_members(oid, second)] == [member.id]
    service.save(oid, 'Tecnologia', member.id, second)
    assert service.repository.get(oid, second)['name'] == 'Tecnologia'
    other = OrganizationAdminService(db, ctx).create('Outra', template='BUSINESS')
    with pytest.raises(PermissionError): service.list(other.id)
    with pytest.raises(ValueError): service.assign(oid, second, 999999)
    with pytest.raises(ValueError): service.assign(oid, 999999, member.id)
    ctx.current_user = SimpleNamespace(id=ctx.current_user.id, is_superuser=False)
    ctx.permissions.clear(); ctx.memberships[0].role = 'VIEWER'
    db.connect().execute("UPDATE organization_members SET role='VIEWER' WHERE organization_id=? AND user_id=?",
                         (oid, ctx.current_user.id))
    with pytest.raises(Exception): service.save(oid, 'Sem acesso')
    actions = {row['action'] for row in db.fetch_all('SELECT action FROM audit_log WHERE organization_id=?', (oid,))}
    assert {'DEPARTMENT_UPDATED', 'DEPARTMENT_MEMBER_ASSIGNED'} <= actions
    db.close()


def test_admin_cannot_assign_elevated_roles_or_deactivate_peer(tmp_path):
    from app.errors.auth_exceptions import MembershipError
    db = Database(str(tmp_path / 'privileges.db')); ctx = SessionContext(); auth = AuthService(db, ctx)
    auth.register_first_user(RegistrationRequest(display_name='Owner', username='owner', password='senha-segura',
        password_confirmation='senha-segura', template_code='BUSINESS', organization_name='Empresa'))
    oid = ctx.active_organization.id; service = MemberService(db, ctx)
    admin, _ = service.create_user(oid, 'Admin', 'admin', 'senha-segura', role='ADMIN')
    peer, _ = service.create_user(oid, 'Peer', 'peer', 'senha-segura', role='ADMIN')
    owner_id = ctx.current_user.id
    admin_context = SessionContext()
    from app.models.user_model import UserModel
    admin_context.login(UserModel.from_entity(service.users.find_by_id(admin.id)), 2, ctx.active_organization,
                        service.members.find_by_user(admin.id))
    limited = MemberService(db, admin_context)
    for role in ('OWNER', 'ADMIN'):
        with pytest.raises(MembershipError):
            limited.create_user(oid, 'Novo', 'novo', 'senha-segura', role=role)
    with pytest.raises(MembershipError): limited.deactivate(oid, owner_id)
    with pytest.raises(MembershipError): limited.deactivate(oid, peer.id)
    with pytest.raises(MembershipError): limited.remove(oid, peer.id)
    assert service.members.find(oid, owner_id).status == 'ACTIVE'
    assert service.members.find(oid, peer.id).status == 'ACTIVE'
    db.close()


def test_member_view_reactivate_emits_selected_user():
    from PyQt6.QtWidgets import QApplication, QPushButton
    from app.views.member_management_view import MemberManagementView
    app = QApplication.instance() or QApplication([])
    view = MemberManagementView(); calls = []
    view.reactivate_requested.connect(calls.append)
    member = SimpleNamespace(role='VIEWER', status='INACTIVE', joined_at=None, created_at='2026')
    user = SimpleNamespace(id=42, display_name='Bia', username='bia', email=None, last_login_at=None)
    view.set_members([(member, user)]); view.table.selectRow(0); view.show(); app.processEvents()
    button = next(button for button in view.findChildren(QPushButton) if button.text() == 'Reativar')
    button.click(); assert calls == [42]
    view.close()
