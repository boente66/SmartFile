from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget,
                             QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)
from app.i18n.translator import tr


class DepartmentDialog(QDialog):
    def __init__(self, service, member_service, organization_id, parent=None):
        super().__init__(parent)
        self.service, self.member_service, self.organization_id = service, member_service, organization_id
        self.setWindowTitle(tr('Departamentos')); self.resize(760, 520)
        root = QVBoxLayout(self)
        root.addWidget(QLabel(tr('Departamentos')))
        self.departments = QListWidget(); self.departments.currentRowChanged.connect(self._show_members)
        root.addWidget(self.departments, 1)
        row = QHBoxLayout(); root.addLayout(row)
        for label, callback in (('Criar departamento', self.create), ('Editar departamento', self.edit),
                                ('Definir responsável', self.manager), ('Vincular ou transferir', self.assign)):
            if self.service.context.has_permission('department.manage'):
                button = QPushButton(tr(label)); button.clicked.connect(callback); row.addWidget(button)
        root.addWidget(QLabel(tr('Integrantes do departamento')))
        self.members = QListWidget(); root.addWidget(self.members, 1)
        self.reload()

    def reload(self):
        self.departments.clear()
        for department in self.service.list(self.organization_id):
            item = QListWidgetItem(department['name']); item.setData(Qt.ItemDataRole.UserRole, department['id'])
            self.departments.addItem(item)
        self.members.clear()

    def _selected(self):
        item = self.departments.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _show_members(self):
        self.members.clear(); department_id = self._selected()
        if department_id is not None:
            for user in self.service.list_members(self.organization_id, department_id):
                self.members.addItem(f"{user['display_name']} ({user['username']})")

    def _run(self, operation):
        try: operation(); self.reload()
        except Exception as exc: QMessageBox.warning(self, tr('Erro'), str(exc))

    def create(self):
        name, ok = QInputDialog.getText(self, tr('Criar departamento'), tr('Nome:'))
        if ok: self._run(lambda: self.service.save(self.organization_id, name))

    def edit(self):
        department_id = self._selected()
        if department_id is None: return
        current = self.service.repository.get(self.organization_id, department_id)
        name, ok = QInputDialog.getText(self, tr('Editar departamento'), tr('Nome:'), text=current['name'])
        if ok: self._run(lambda: self.service.save(self.organization_id, name, current['manager_user_id'], department_id))

    def _choose_member(self):
        available = [(member, user) for member, user in self.member_service.list_members(self.organization_id) if member.status == 'ACTIVE']
        names = [f'{user.display_name} ({user.username})' for _, user in available]
        if not names: return None
        value, ok = QInputDialog.getItem(self, tr('Colaboradores'), tr('Selecione um colaborador:'), names, 0, False)
        return available[names.index(value)][1].id if ok else None

    def manager(self):
        department_id = self._selected()
        if department_id is None: return
        current = self.service.repository.get(self.organization_id, department_id)
        user_id = self._choose_member()
        if user_id is not None: self._run(lambda: self.service.save(self.organization_id, current['name'], user_id, department_id))

    def assign(self):
        department_id = self._selected()
        if department_id is None: return
        user_id = self._choose_member()
        if user_id is not None: self._run(lambda: self.service.assign(self.organization_id, department_id, user_id))
