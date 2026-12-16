from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.entities.organization_entity import OrganizationEntity
from app.entities.organization_member_entity import OrganizationMemberEntity
from app.errors.auth_exceptions import AuthenticationError
from app.models.user_model import UserModel


ROLE_PERMISSIONS = {
    "OWNER": {"*"},
    "ADMIN": {"studio.view", "studio.edit", "studio.test", "document.*", "folder.*", "tools.use", "organization.view", "organization.create", "organization.update", "member.view", "member.add", "member.create_user", "member.change_role", "member.deactivate", "member.remove", "department.view", "department.manage", "profile.view", "profile.update", "session.view", "session.revoke", "cloud.view", "cloud.connect", "cloud.disconnect", "cloud.sync", "cloud.configure_provider", "transport.configure", "document.request.*", "delivery.*", "audit.view", "validation.*"},
    "EDITOR": {"validation.create", "validation.view", "validation.export", "document.create", "document.import", "document.update", "document.open", "document.view", "document.search", "folder.*", "tools.use", "organization.view", "organization.create", "profile.view", "profile.update", "session.view", "session.revoke", "cloud.view", "cloud.sync", "document.request.view", "document.request.create", "document.request.update", "delivery.create", "delivery.send", "delivery.receive", "delivery.view", "delivery.download", "delivery.acknowledge"},
    "VIEWER": {"validation.view", "validation.export", "document.view", "document.open", "document.search", "organization.view", "profile.view", "profile.update", "session.view", "session.revoke", "cloud.view", "document.request.view", "delivery.receive", "delivery.view", "delivery.download", "delivery.acknowledge"},
}


@dataclass(slots=True)
class SessionContext:
    current_user: UserModel | None = None
    session_id: int | None = None
    active_organization: OrganizationEntity | None = None
    memberships: list[OrganizationMemberEntity] = field(default_factory=list)
    permissions: set[str] = field(default_factory=set)
    login_at: datetime | None = None
    last_activity_at: datetime | None = None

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
        if "*" in self.permissions or permission in self.permissions:
            return True
        prefix = permission.split(".", 1)[0] + ".*"
        return prefix in self.permissions

    def require_permission(self, permission: str) -> None:
        if not self.has_permission(permission):
            raise AuthenticationError("Permissão insuficiente para esta operação.")

    def require_organization_permission(self, organization_id: int, permission: str) -> None:
        if not self.is_authenticated():
            raise AuthenticationError("Entre no SmartFile para continuar.")
        membership = next((item for item in self.memberships
                           if item.organization_id == organization_id and item.user_id == getattr(self.current_user, "id", None) and item.status == "ACTIVE"), None)
        if membership is None:
            raise AuthenticationError("Usuário não pertence a esta organização.")
        permissions = ROLE_PERMISSIONS.get(membership.role, set())
        prefix = permission.split(".", 1)[0] + ".*"
        if not (self.is_system_admin() or "*" in permissions or permission in permissions or prefix in permissions):
            raise AuthenticationError("Permissão insuficiente para esta operação.")

    def _refresh_permissions(self) -> None:
        membership = next((m for m in self.memberships if m.organization_id == getattr(self.active_organization, "id", None) and m.user_id == getattr(self.current_user, "id", None) and m.status == "ACTIVE"), None)
        self.permissions = set(ROLE_PERMISSIONS.get(membership.role, set())) if membership else set()
        if getattr(self.current_user, "is_superuser", False):
            self.permissions.add("*")
