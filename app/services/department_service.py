from app.repositories.department_repository import DepartmentRepository
from app.repositories.organization_member_repository import OrganizationMemberRepository
from app.services.audit_service import AuditService
from app.services.organization_feature_service import OrganizationFeatureService


class DepartmentService:
    """Departamentos pertencem à organização ativa; cada membro tem no máximo um setor."""
    def __init__(self, database, context):
        self.database, self.context = database, context
        self.repository = DepartmentRepository(database)
        self.members = OrganizationMemberRepository(database=database)
        self.audit = AuditService(database, context)
        self.features = OrganizationFeatureService(database, context)

    def _require(self, organization_id, permission):
        if not self.context.is_authenticated() or organization_id != getattr(self.context.active_organization, 'id', None):
            raise PermissionError('Ative a organização antes de gerenciar departamentos.')
        self.context.require_organization_permission(organization_id, permission)
        organization = self.context.active_organization
        if (getattr(organization, 'usage_type', 'INDIVIDUAL') != 'ORGANIZATION'
                or not self.features.for_organization(organization).has('access_control')):
            raise PermissionError('Departamentos não estão disponíveis neste espaço.')

    def _active_member(self, organization_id, user_id):
        member = self.members.find(organization_id, user_id)
        if member is None or member.status != 'ACTIVE':
            raise ValueError('Selecione um colaborador ativo desta organização.')

    def list(self, organization_id):
        self._require(organization_id, 'department.view')
        return self.repository.list(organization_id)

    def list_members(self, organization_id, department_id):
        self._require(organization_id, 'department.view')
        self._department(organization_id, department_id)
        return self.repository.members(organization_id, department_id)

    def _department(self, organization_id, department_id):
        row = self.repository.get(organization_id, department_id)
        if row is None: raise ValueError('Departamento não encontrado nesta organização.')
        return row

    def save(self, organization_id, name, manager_user_id=None, department_id=None):
        self._require(organization_id, 'department.manage')
        name = ' '.join(name.split())
        if not name or len(name) > 100: raise ValueError('Informe um nome de até 100 caracteres.')
        if manager_user_id is not None: self._active_member(organization_id, manager_user_id)
        if department_id is not None: self._department(organization_id, department_id)
        with self.database.transaction():
            if department_id is None:
                department_id = self.repository.create(organization_id, name, manager_user_id)
            else:
                self.repository.update(organization_id, department_id, name, manager_user_id)
            self.audit.record('DEPARTMENT_UPDATED', organization_id=organization_id, target_type='department', target_id=department_id, description='Departamento salvo')
        return department_id

    def assign(self, organization_id, department_id, user_id):
        self._require(organization_id, 'department.manage')
        self._department(organization_id, department_id)
        self._active_member(organization_id, user_id)
        with self.database.transaction():
            self.repository.assign(organization_id, department_id, user_id)
            self.audit.record('DEPARTMENT_MEMBER_ASSIGNED', organization_id=organization_id, target_type='department', target_id=department_id, description='Colaborador vinculado ao departamento', details={'user_id': user_id})
