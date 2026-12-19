from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.entities.organization_entity import OrganizationEntity
from app.entities.organization_member_entity import OrganizationMemberEntity
from app.errors.auth_exceptions import AuthenticationError
from app.models.user_model import UserModel


ROLE_PERMISSIONS = {
    "OWNER": {"*"},
    "ADMIN": {"studio.view", "studio.edit", "studio.test", "document.*", "folder.*", "tools.use", "organization.view", "organization.create", "organization.update", "member.view", "member.add", "member.create_user", "member.change_role", "member.deactivate", "member.remove", "department.view", "department.manage", "profile.view", "profile.update", "session.view", "session.revoke", "cloud.view", "cloud.connect", "cloud.disconnect", "cloud.sync", "cloud.configure_provider", "transport.configure", "document.request.*", "delivery.*", "audit.view", "validation.*"},
    # Organization collaborators may add and consult documents but cannot mutate
    # catalog records or administer logical folders after inclusion.
    "EDITOR": {"validation.create", "validation.view", "validation.export", "document.create", "document.import", "document.favorite", "document.open", "document.view", "document.search", "tools.use", "organization.view", "organization.create", "profile.view", "profile.update", "session.view", "session.revoke", "cloud.view", "cloud.sync", "document.request.view", "document.request.create", "document.request.update", "delivery.create", "delivery.send", "delivery.receive", "delivery.view", "delivery.download", "delivery.acknowledge"},
    "VIEWER": {"validation.view", "validation.export", "document.view", "document.open", "document.search", "organization.view", "profile.view", "profile.update", "session.view", "session.revoke", "cloud.view", "document.request.view", "delivery.receive", "delivery.view", "delivery.download", "delivery.acknowledge"},
}


@dataclass(slots=True)
class SessionContext:
    current_user: UserModel | None = None
    session_id: int | None = None
    active_organization: OrganizationEntity | None = None
    memberships: list[OrganizationMemberEntity] = field(default_factory=list)
    permissions: set[str] = field(default_factory=set)
    _role_permissions: set[str] = field(default_factory=set, repr=False)
    login_at: datetime | None = None
    last_activity_at: datetime | None = None
    database: object | None = field(default=None, repr=False)

    def is_authenticated(self) -> bool:
        return self.current_user is not None and self.session_id is not None

    def is_system_admin(self) -> bool:
        return bool(self.current_user and self.current_user.is_superuser)

    def login(self, user, session_id, organization, memberships) -> None:
        self.current_user = user; self.session_id = session_id
        self.active_organization = organization; self.memberships = list(memberships)
        self.login_at = self.last_activity_at = datetime.now().astimezone()
        self._refresh_permissions()

    def logout(self) -> None:
        self.current_user = None; self.session_id = None; self.active_organization = None
        self.memberships.clear(); self.permissions.clear(); self.login_at = None; self.last_activity_at = None

    def set_active_organization(self, organization: OrganizationEntity) -> None:
        if not any(m.organization_id == organization.id and m.user_id == getattr(self.current_user, "id", None) and m.status == "ACTIVE" for m in self.memberships):
            raise AuthenticationError("Usuário não pertence a esta organização.")
        self.active_organization = organization; self._refresh_permissions()

    def has_permission(self, permission: str) -> bool:
        permissions = self.permissions
        if self.database is not None and self.is_authenticated():
            live = self._live_permissions()
            # Keep any caller-imposed narrowing while never allowing it to exceed
            # the current organization role.
            permissions = live if self.permissions == self._role_permissions else self.permissions & live
        if "*" in permissions or permission in permissions:
            return True
        prefix = permission.split(".", 1)[0] + ".*"
        return prefix in permissions

    def require_permission(self, permission: str) -> None:
        if not self.has_permission(permission):
            raise AuthenticationError("Permissão insuficiente para esta operação.")

    def _live_permissions(self) -> set[str]:
        """Resolve current session and organization role without trusting cached grants."""
        user_id = getattr(self.current_user, "id", None)
        user = self.database.fetch_one("SELECT is_active FROM users WHERE id=?", (user_id,))
        session = self.database.fetch_one(
            "SELECT revoked_at,expires_at FROM sessions WHERE id=? AND user_id=?",
            (self.session_id, user_id),
        )
        if not user or not user["is_active"] or not session or session["revoked_at"]:
            return set()
        if session["expires_at"] and datetime.fromisoformat(session["expires_at"]) <= datetime.now(timezone.utc):
            return set()
        organization_id = getattr(self.active_organization, "id", None)
        row = self.database.fetch_one(
            "SELECT role,status FROM organization_members WHERE organization_id=? AND user_id=?",
            (organization_id, user_id),
        ) if organization_id is not None else None
        if not row or row["status"] != "ACTIVE":
            return set()
        permissions = set(ROLE_PERMISSIONS.get(row["role"], set()))
        if getattr(self.current_user, "is_superuser", False):
            permissions.add("*")
        return permissions

    def require_organization_permission(self, organization_id: int, permission: str) -> None:
        if not self.is_authenticated():
            raise AuthenticationError("Entre no SmartFile para continuar.")
        user_id = getattr(self.current_user, "id", None)
        membership = next((item for item in self.memberships
                           if item.organization_id == organization_id and item.user_id == user_id and item.status == "ACTIVE"), None)
        live_role = None
        if self.database is not None:
            user = self.database.fetch_one("SELECT is_active FROM users WHERE id=?", (user_id,))
            session = self.database.fetch_one(
                "SELECT revoked_at,expires_at FROM sessions WHERE id=? AND user_id=?",
                (self.session_id, user_id),
            )
            if not user or not user["is_active"] or not session or session["revoked_at"]:
                raise AuthenticationError("A sessão ou a conta foi revogada. Entre novamente.")
            if session["expires_at"] and datetime.fromisoformat(session["expires_at"]) <= datetime.now(timezone.utc):
                raise AuthenticationError("A sessão expirou. Entre novamente.")
            row = self.database.fetch_one(
                "SELECT role,status FROM organization_members WHERE organization_id=? AND user_id=?",
                (organization_id, user_id),
            )
            if row is None or row["status"] != "ACTIVE":
                raise AuthenticationError("O vínculo com esta organização foi removido ou desativado.")
            live_role = row["role"]
        if membership is None:
            raise AuthenticationError("Usuário não pertence a esta organização.")
        if live_role is not None:
            membership.role = live_role
        permissions = set(ROLE_PERMISSIONS.get(live_role or membership.role, set()))
        if self.database is not None and self.permissions != self._role_permissions:
            permissions &= self.permissions
        prefix = permission.split(".", 1)[0] + ".*"
        if not (self.is_system_admin() or "*" in permissions or permission in permissions or prefix in permissions):
            raise AuthenticationError("Permissão insuficiente para esta operação.")

    def _refresh_permissions(self) -> None:
        membership = next((m for m in self.memberships if m.organization_id == getattr(self.active_organization, "id", None) and m.user_id == getattr(self.current_user, "id", None) and m.status == "ACTIVE"), None)
        session_live = True
        if self.database is not None and self.is_authenticated() and self.active_organization is not None:
            user_row = self.database.fetch_one(
                "SELECT is_active FROM users WHERE id=?", (self.current_user.id,),
            )
            session_row = self.database.fetch_one(
                "SELECT revoked_at,expires_at FROM sessions WHERE id=? AND user_id=?",
                (self.session_id, self.current_user.id),
            )
            session_live = bool(user_row and user_row["is_active"] and session_row and not session_row["revoked_at"])
            if session_live and session_row["expires_at"]:
                session_live = datetime.fromisoformat(session_row["expires_at"]) > datetime.now(timezone.utc)
            row = self.database.fetch_one(
                "SELECT role,status FROM organization_members WHERE organization_id=? AND user_id=?",
                (self.active_organization.id, self.current_user.id),
            )
            if not session_live or row is None or row["status"] != "ACTIVE":
                membership = None
            elif membership is None:
                membership = OrganizationMemberEntity(
                    organization_id=self.active_organization.id,
                    user_id=self.current_user.id, role=row["role"], status=row["status"],
                )
                self.memberships.append(membership)
            else:
                membership.role = row["role"]
                membership.status = row["status"]
        self.permissions = set(ROLE_PERMISSIONS.get(membership.role, set())) if membership else set()
        if session_live and getattr(self.current_user, "is_superuser", False):
            self.permissions.add("*")
        self._role_permissions = set(self.permissions)
