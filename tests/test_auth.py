from pathlib import Path
from dataclasses import replace

import pytest

from app.auth.session_context import SessionContext
from app.database.database import Database
from app.database.migrations import CURRENT_SCHEMA_VERSION
from app.errors.auth_exceptions import (
    AccountDeletionError, EmailAlreadyExistsError, InvalidCredentialsError, PasswordPolicyError,
    PasswordRecoveryError, RegistrationError, UserAlreadyExistsError, UserInactiveError,
)
from app.models.registration_request import RegistrationRequest
from app.entities.organization_entity import OrganizationEntity
from app.entities.organization_member_entity import OrganizationMemberEntity
from app.services.auth_service import AuthService


def _request(template="PERSONAL", username="pessoa", email="pessoa@example.com"):
    return RegistrationRequest(
        display_name="Pessoa Teste", username=username, email=email, phone=None,
        password="senha-segura", password_confirmation="senha-segura",
        template_code=template,
    )


def test_first_access_registration_hash_membership_session_and_logout(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db")); context = SessionContext()
    auth = AuthService(database, context)
    assert auth.has_users() is False

    user = auth.register_first_user(_request())

    stored = database.fetch_one("SELECT * FROM users WHERE id=?", (user.id,))
    member = database.fetch_one("SELECT * FROM organization_members WHERE user_id=?", (user.id,))
    session = database.fetch_one("SELECT * FROM sessions WHERE user_id=?", (user.id,))
    assert stored["password_hash"].startswith("$argon2id$")
    assert stored["is_superuser"] == 1
    assert "senha-segura" not in stored["password_hash"]
    assert member["role"] == "OWNER"
    assert session["token_hash"] and "senha" not in session["token_hash"]
    assert context.is_authenticated() and context.has_permission("document.import")

    session_id = context.session_id; auth.logout()
    assert context.is_authenticated() is False
    assert database.fetch_one("SELECT revoked_at FROM sessions WHERE id=?", (session_id,))["revoked_at"]


def test_registration_keeps_business_profile_with_empty_template_and_isolation(tmp_path):
    database=Database(str(tmp_path/'smartfile.db')); auth=AuthService(database,SessionContext())
    auth.register_first_user(_request())
    original=auth.session_context.active_organization.id
    request=replace(_request(template='EMPTY',username='empresa',email='empresa@example.com'),
                    usage_type='ORGANIZATION',profile_code='BUSINESS',organization_name='Empresa')
    user=auth.register_user(request)
    org=auth.session_context.active_organization
    assert (org.usage_type,org.profile_code,org.template_code)==('ORGANIZATION','BUSINESS','EMPTY')
    assert not user.is_superuser and org.id!=original
    assert not database.fetch_one('SELECT 1 FROM organization_members WHERE user_id=? AND organization_id=?',(user.id,original))
    assert not database.fetch_one('SELECT 1 FROM folders WHERE organization_id=?',(org.id,))
    from app.services.organization_feature_service import OrganizationFeatureService
    assert OrganizationFeatureService(database).for_organization(org).has('access_control')
    reopened=Database(str(tmp_path/'smartfile.db'))
    row=reopened.fetch_one('SELECT usage_type,profile_code,template_code FROM organizations WHERE id=?',(org.id,))
    assert tuple(row)==('ORGANIZATION','BUSINESS','EMPTY')


def test_individual_registration_retains_separate_profile_and_template(tmp_path):
    database=Database(str(tmp_path/'individual.db')); auth=AuthService(database)
    request=replace(_request(template='EMPTY'),usage_type='INDIVIDUAL',profile_code='STUDENT')
    auth.register_first_user(request)
    org=auth.session_context.active_organization
    assert (org.usage_type,org.profile_code,org.template_code)==('INDIVIDUAL','STUDENT','EMPTY')
    assert not database.fetch_one('SELECT 1 FROM folders WHERE organization_id=?',(org.id,))


def test_first_registration_business_empty_has_business_capabilities(tmp_path):
    from app.services.organization_feature_service import OrganizationFeatureService
    database=Database(str(tmp_path/'business.db')); auth=AuthService(database)
    auth.register_first_user(replace(_request(template='EMPTY'),usage_type='ORGANIZATION',profile_code='BUSINESS'))
    org=auth.session_context.active_organization
    assert org.template_code=='EMPTY' and org.profile_code=='BUSINESS'
    assert OrganizationFeatureService(database).for_organization(org).has('access_control')


def test_existing_organization_usage_migrates_from_profile(tmp_path):
    path=tmp_path/'migration.db'; database=Database(str(path))
    database.execute_query("UPDATE organizations SET profile_code='BUSINESS'")
    database.execute_query('ALTER TABLE organizations DROP COLUMN usage_type')
    database.execute_query('PRAGMA user_version=27')
    database.close()
    upgraded=Database(str(path))
    assert upgraded.fetch_one('SELECT usage_type,profile_code FROM organizations WHERE is_default=1')['usage_type']=='ORGANIZATION'


@pytest.mark.parametrize(
    ("template", "expected"),
    [("PERSONAL", 6), ("STUDENT", 6), ("BUSINESS", 8), ("EMPTY", 0)],
)
def test_initial_folder_templates_are_logical_and_persistent(tmp_path: Path, template, expected):
    database = Database(str(tmp_path / f"{template}.db")); auth = AuthService(database)
    auth.register_first_user(_request(template=template))
    organization_id = auth.session_context.active_organization.id
    folders = database.fetch_all("SELECT * FROM folders WHERE organization_id=? AND status='ACTIVE'", (organization_id,))
    assert len(folders) == expected
    assert not any((database.storage_dir / row["name"]).exists() for row in folders)
    reopened = Database(str(tmp_path / f"{template}.db"))
    assert len(reopened.fetch_all("SELECT * FROM folders WHERE organization_id=? AND status='ACTIVE'", (organization_id,))) == expected


def test_login_wrong_password_inactive_and_change_password(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db")); first = AuthService(database)
    user = first.register_first_user(_request()); first.logout()
    auth = AuthService(database, SessionContext())
    with pytest.raises(InvalidCredentialsError): auth.login("pessoa", "incorreta")
    logged = auth.login("PESSOA@EXAMPLE.COM", "senha-segura")
    assert logged.id == user.id and auth.session_context.is_authenticated()
    auth.change_password("senha-segura", "nova-senha-123", "nova-senha-123"); auth.logout()
    assert auth.login("pessoa", "nova-senha-123").id == user.id
    entity = auth.users.find_by_id(user.id); entity.is_active=False; auth.users.update(entity); auth.logout()
    with pytest.raises(UserInactiveError): auth.login("pessoa", "nova-senha-123")


def test_password_policy_and_duplicate_registration_are_rejected(tmp_path: Path):
    auth = AuthService(Database(str(tmp_path / "smartfile.db")))
    weak = replace(_request(), password="curta", password_confirmation="curta")
    with pytest.raises(PasswordPolicyError): auth.register_first_user(weak)
    auth.register_first_user(_request())
    with pytest.raises(UserAlreadyExistsError): auth.register_first_user(_request())
    with pytest.raises(EmailAlreadyExistsError):
        auth.register_first_user(_request(username="outra", email="pessoa@example.com"))


def test_registration_rolls_back_everything_when_template_fails(tmp_path: Path, monkeypatch):
    database = Database(str(tmp_path / "smartfile.db")); auth = AuthService(database)
    monkeypatch.setattr(auth.templates, "create_template_folders", lambda *_args: (_ for _ in ()).throw(RuntimeError("falha")))
    with pytest.raises(RegistrationError): auth.register_first_user(_request())
    assert database.fetch_one("SELECT COUNT(*) total FROM users")["total"] == 0
    assert database.fetch_one("SELECT COUNT(*) total FROM sessions")["total"] == 0
    assert database.fetch_one("SELECT COUNT(*) total FROM organization_members")["total"] == 0


def test_additional_local_user_gets_isolated_organization_and_template(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db")); auth = AuthService(database)
    first = auth.register_first_user(_request())
    first_organization = auth.session_context.active_organization.id
    auth.logout()

    second = auth.register_user(
        _request(template="STUDENT", username="estudante", email="estudante@example.com")
    )
    second_organization = auth.session_context.active_organization.id

    assert second.id != first.id and second.is_superuser is False
    assert second_organization != first_organization
    membership = auth.members.find(second_organization, second.id)
    assert membership is not None and membership.role == "OWNER"
    folders = database.fetch_all(
        "SELECT name FROM folders WHERE organization_id=? AND status='ACTIVE' ORDER BY name",
        (second_organization,),
    )
    assert {row["name"] for row in folders} == set(auth.templates.TEMPLATES["STUDENT"])
    assert auth.members.find(first_organization, second.id) is None


def test_additional_registration_rolls_back_all_records(tmp_path: Path, monkeypatch):
    database = Database(str(tmp_path / "smartfile.db")); auth = AuthService(database)
    auth.register_first_user(_request()); auth.logout()
    before_organizations = database.fetch_one("SELECT COUNT(*) total FROM organizations")["total"]
    monkeypatch.setattr(
        auth.templates,
        "create_template_folders",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("falha")),
    )

    with pytest.raises(RegistrationError):
        auth.register_user(_request(username="outra", email="outra@example.com"))

    assert auth.users.find_by_username("outra") is None
    assert database.fetch_one("SELECT COUNT(*) total FROM organizations")["total"] == before_organizations


def test_auth_migration_is_idempotent(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db")); Database(str(tmp_path / "smartfile.db"))
    tables = {row["name"] for row in database.fetch_all("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {
        "users", "sessions", "organization_members", "password_recovery_codes"
    } <= tables
    assert (
        database.connect().execute("PRAGMA user_version").fetchone()[0]
        == CURRENT_SCHEMA_VERSION
    )


def test_recovery_codes_are_hashed_and_generated_only_when_needed(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db"))
    auth = AuthService(database)
    user = auth.register_first_user(_request())

    codes = auth.ensure_recovery_codes()
    stored = database.fetch_all(
        "SELECT code_hash FROM password_recovery_codes WHERE user_id=?",
        (user.id,),
    )

    assert len(codes) == len(stored) == 5
    assert len(set(codes)) == 5
    assert all(code.startswith("SF-") for code in codes)
    assert all(row["code_hash"].startswith("$argon2id$") for row in stored)
    assert not any(
        code.replace("-", "") in row["code_hash"]
        for code in codes
        for row in stored
    )
    assert auth.ensure_recovery_codes() == ()


def test_recovery_code_resets_password_once_and_revokes_sessions(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db"))
    setup = AuthService(database)
    user = setup.register_first_user(_request())
    code = setup.ensure_recovery_codes()[0]
    setup.logout()

    active = AuthService(database, SessionContext())
    active.login("pessoa", "senha-segura")
    active_session_id = active.session_context.session_id

    recovery = AuthService(database, SessionContext())
    recovery.reset_password_with_recovery_code(
        "pessoa@example.com", code, "nova-senha-123", "nova-senha-123"
    )

    assert database.fetch_one(
        "SELECT revoked_at FROM sessions WHERE id=?", (active_session_id,)
    )["revoked_at"]
    with pytest.raises(InvalidCredentialsError):
        AuthService(database).login("pessoa", "senha-segura")
    assert AuthService(database).login("pessoa", "nova-senha-123").id == user.id
    with pytest.raises(PasswordRecoveryError):
        recovery.reset_password_with_recovery_code(
            "pessoa", code, "outra-senha-123", "outra-senha-123"
        )


def test_invalid_recovery_data_is_generic_and_does_not_change_password(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db"))
    auth = AuthService(database)
    auth.register_first_user(_request())
    auth.ensure_recovery_codes()
    auth.logout()

    with pytest.raises(PasswordRecoveryError):
        auth.reset_password_with_recovery_code(
            "pessoa", "SF-AAAA-AAAA-AAAA-AAAÉ", "nova-senha-123", "nova-senha-123"
        )

    with pytest.raises(
        PasswordRecoveryError,
        match="Não foi possível validar os dados de recuperação",
    ):
        auth.reset_password_with_recovery_code(
            "pessoa", "SF-AAAA-AAAA-AAAA-AAAA", "nova-senha-123", "nova-senha-123"
        )
    with pytest.raises(PasswordRecoveryError) as missing:
        auth.reset_password_with_recovery_code(
            "inexistente", "SF-AAAA-AAAA-AAAA-AAAA", "nova-senha-123", "nova-senha-123"
        )
    assert "validar os dados" in str(missing.value)
    assert auth.login("pessoa", "senha-segura").username == "pessoa"


def test_regenerating_recovery_codes_invalidates_previous_codes(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db"))
    auth = AuthService(database)
    auth.register_first_user(_request())
    previous = auth.ensure_recovery_codes()
    current = auth.regenerate_recovery_codes("senha-segura")
    auth.logout()

    assert set(previous).isdisjoint(current)
    with pytest.raises(PasswordRecoveryError):
        auth.reset_password_with_recovery_code(
            "pessoa", previous[0], "nova-senha-123", "nova-senha-123"
        )
    auth.reset_password_with_recovery_code(
        "pessoa", current[0], "nova-senha-123", "nova-senha-123"
    )


def test_migration_promotes_first_active_user_to_system_administrator(tmp_path: Path):
    path = tmp_path / "smartfile.db"; database = Database(str(path)); auth = AuthService(database)
    user = auth.register_first_user(_request())
    database.execute_query("UPDATE users SET is_superuser=0 WHERE id=?", (user.id,))
    database.connect().execute("PRAGMA user_version=10"); database.close()
    reopened = Database(str(path))
    assert reopened.fetch_one("SELECT is_superuser FROM users WHERE id=?", (user.id,))["is_superuser"] == 1
    assert (
        reopened.connect().execute("PRAGMA user_version").fetchone()[0]
        == CURRENT_SCHEMA_VERSION
    )


def test_repeated_failures_lock_account_without_revealing_credentials(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db")); auth = AuthService(database)
    auth.register_first_user(_request()); auth.logout()
    for _ in range(5):
        with pytest.raises(InvalidCredentialsError):
            auth.login("pessoa", "senha-incorreta")
    from app.errors.auth_exceptions import UserLockedError
    with pytest.raises(UserLockedError):
        auth.login("pessoa", "senha-segura")


def test_session_context_switches_only_to_linked_organization():
    context = SessionContext()
    first = OrganizationEntity(id=1, name="Primeira")
    second = OrganizationEntity(id=2, name="Segunda")
    memberships = [
        OrganizationMemberEntity(organization_id=1, user_id=1, role="OWNER"),
        OrganizationMemberEntity(organization_id=2, user_id=1, role="EDITOR"),
    ]
    from app.models.user_model import UserModel
    user = UserModel(1, "pessoa", None, "Pessoa", None, True, False, None)
    context.login(user, 1, first, memberships)
    context.set_active_organization(second)
    assert context.active_organization.id == 2
    assert context.has_permission("document.import") is True
    assert context.has_permission("document.update") is False
    assert context.has_permission("document.delete") is False
    assert context.has_permission("folder.create") is False
    assert context.has_permission("folder.update") is False
    assert context.has_permission("folder.delete") is False
    assert context.has_permission("document.favorite") is True
    with pytest.raises(Exception):
        context.set_active_organization(OrganizationEntity(id=3, name="Terceira"))


def test_delete_account_anonymizes_identity_revokes_sessions_and_allows_new_setup(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db")); auth = AuthService(database)
    user = auth.register_first_user(_request())
    avatar = database.data_dir / "avatars" / "fake.png"; avatar.parent.mkdir(exist_ok=True); avatar.write_bytes(b"avatar")
    entity = auth.users.find_by_id(user.id); entity.avatar_path = str(avatar); auth.users.update(entity)

    with pytest.raises(AccountDeletionError):
        auth.delete_current_account("senha-incorreta", "EXCLUIR")
    auth.delete_current_account("senha-segura", "EXCLUIR")

    deleted = auth.users.find_by_id(user.id)
    assert deleted.is_active is False and deleted.email is None
    assert deleted.username.startswith(f"deleted_{user.id}_")
    assert deleted.display_name == "Conta excluída" and deleted.avatar_path is None
    assert auth.session_context.is_authenticated() is False and auth.has_users() is False
    assert not avatar.exists()
    assert database.fetch_one(
        "SELECT COUNT(*) total FROM sessions WHERE user_id=? AND revoked_at IS NULL", (user.id,)
    )["total"] == 0
    assert database.fetch_one(
        "SELECT status FROM organization_members WHERE user_id=?", (user.id,)
    )["status"] == "REMOVED"
    replacement = auth.register_first_user(_request(username="nova", email="nova@example.com"))
    assert replacement.is_active and auth.session_context.is_authenticated()


def test_delete_account_requires_ownership_transfer_when_other_members_exist(tmp_path: Path):
    database = Database(str(tmp_path / "smartfile.db")); auth = AuthService(database)
    owner = auth.register_first_user(_request())
    organization_id = auth.session_context.active_organization.id
    from app.services.member_service import MemberService
    MemberService(database, auth.session_context).create_user(
        organization_id, "Outro usuário", "outro", "senha-temporaria", role="EDITOR"
    )
    with pytest.raises(AccountDeletionError, match="Transfira a propriedade"):
        auth.delete_current_account("senha-segura", "EXCLUIR")
    assert auth.users.find_by_id(owner.id).is_active is True
