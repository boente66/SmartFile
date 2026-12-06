from __future__ import annotations

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QDialog,QMessageBox,QListWidget,QListWidgetItem,QVBoxLayout,QDialogButtonBox,QLabel

from app.services.remote_inventory_service import RemoteInventoryService
from app.views.remote_mount_dialog import RemoteMountDialog
from app.views.remote_workspace_dialog import RemoteWorkspaceDialog
from app.workers.remote_inventory_worker import (
    MulticloudReconciliationWorker,RemoteBrowseWorker,RemoteInventoryWorker,MulticloudDeletionWorker,DocumentCloudIdentityWorker,
)
from app.services.multicloud_reconciliation_service import MulticloudReconciliationService
from app.services.multicloud_deletion_service import MulticloudDeletionService
from app.services.document_cloud_identity_service import DocumentCloudIdentityService


class RemoteMountController:
    _deletion_workers = {}
    _recovered_installations = set()

    def __init__(self,database,cloud_manager,context,view,parent=None):
        self.database=database;self.cloud_manager=cloud_manager;self.context=context
        self.view=view;self.parent=parent or view
        self.service=RemoteInventoryService(database,cloud_manager,context)
        self.reconciliation=MulticloudReconciliationService(database,cloud_manager,context)
        self.deletions=MulticloudDeletionService(database,cloud_manager,context)
        self.identities=DocumentCloudIdentityService(database,cloud_manager,context)
        self._identity_workers=set()
        self._delete_worker=None
        self._delete_timer=QTimer(self.parent)
        self._delete_timer.setInterval(5000)
        self._delete_timer.timeout.connect(self._run_deletions)
        self._delete_timer.start()
        QTimer.singleShot(0,self._run_deletions)
        self.dialog=None;self.browse_worker=None;self.scan_worker=None;self.plan_worker=None;self._request=0
        self._browse_org_id=None;self._scan_org_id=None
        self._browse_workers=set()
        self._scan_workers=set()
        self._plan_workers=set()
        self._last_org=getattr(context.active_organization,"id",None)
        self._scan_request=0
        self._plan_request=0
        self._pending_browse={}

    def open(self):
        try:
            org=self.context.active_organization
            mounts=self.service.list_mounts(org.id)
            if mounts:
                manager=RemoteWorkspaceDialog(mounts,self.parent)
                try:
                    accounts=self.deletions.account_status(org.id)
                    indicators = "\n".join(
                        f"{row['provider']} · {row['display_name']} · conexão: {row['status']} · "
                        f"exclusões pendentes: {row['pending']} · falhas: {row['errors']} · "
                        f"última sincronização geral: {row['last_sync'] or '—'} · "
                        f"última exclusão confirmada: {row['last_success'] or '—'}" for row in accounts)
                    manager.layout().insertWidget(1,QLabel(indicators,manager))
                except PermissionError:
                    pass
                manager.add_requested.connect(lambda:self._open_mount(org.id))
                manager.scan_requested.connect(lambda mount_id:self._scan(mount_id,org.id))
                manager.unmount_requested.connect(lambda mount_id:self._unmount(org.id,mount_id,manager))
                manager.reconcile_requested.connect(lambda key:self._reconcile(org.id,key))
                manager.delete_requested.connect(lambda:self._select_deletions(org.id, manager))
                manager.link_requested.connect(lambda:self._select_identity(org.id, manager))
                manager.retry_deletions_requested.connect(lambda:self._retry_deletions(org.id, manager))
                manager.exec();return
            self._open_mount(org.id)
        except Exception as exc:QMessageBox.warning(self.parent,"Acervo remoto",str(exc))

    def _open_mount(self,organization_id):
        try:
            org=self.context.active_organization
            if org.id!=organization_id:return
            accounts=self.cloud_manager.accounts_for_organization(org.id)
            if not accounts:raise ValueError("Conecte uma conta OneDrive ou Google Drive primeiro.")
            dialog=RemoteMountDialog(accounts,self.parent);self.dialog=dialog
            dialog.browse_requested.connect(self._browse)
            dialog.finished.connect(lambda _result:self._close_browse(dialog))
            dialog.load_root()
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            if org.id!=getattr(self.context.active_organization,"id",None):return
            account,metadata,logical,collection=dialog.values()
            mount=self.service.mount(org.id,account.id,account.provider,metadata.remote_id,
                                     metadata.name,logical,collection_key=collection)
            self._scan(mount.id,org.id)
        except Exception as exc:QMessageBox.warning(self.parent,"Acervo remoto",str(exc))

    def _select_identity(self, org, parent):
        try:
            if org != getattr(self.context.active_organization, 'id', None): raise PermissionError('Ative a organização.')
            self.context.require_permission('document.view')
            self.context.require_permission('cloud.view')
            dialog=QDialog(parent); dialog.setWindowTitle('Vincular réplica a documento')
            layout=QVBoxLayout(dialog)
            layout.addWidget(QLabel('Selecione um documento local e uma réplica remota. Os conteúdos serão baixados e comparados por SHA-256.'))
            documents=QListWidget(dialog); replicas=QListWidget(dialog)
            for row in self.database.fetch_all("SELECT id,name FROM documents WHERE organization_id=? AND status='ACTIVE' ORDER BY name", (org,)):
                item=QListWidgetItem(f"{row['name']} · documento {row['id']}"); item.setData(Qt.ItemDataRole.UserRole,row['id']); documents.addItem(item)
            for mount in self.service.list_mounts(org):
                for node in self.service.nodes(org,mount.id):
                    if node.node_type!='FILE' or node.status!='ACTIVE': continue
                    item=QListWidgetItem(f"{mount.provider} · conta {mount.cloud_account_id} · {node.logical_path} · ID {node.remote_id}")
                    item.setData(Qt.ItemDataRole.UserRole,node.id); replicas.addItem(item)
            layout.addWidget(QLabel('Documento local')); layout.addWidget(documents)
            layout.addWidget(QLabel('Réplica remota')); layout.addWidget(replicas)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
            if dialog.exec()!=QDialog.DialogCode.Accepted: return
            if not documents.currentItem() or not replicas.currentItem(): raise ValueError('Selecione um documento e uma réplica.')
            worker=DocumentCloudIdentityWorker(self.identities,org,documents.currentItem().data(Qt.ItemDataRole.UserRole),replicas.currentItem().data(Qt.ItemDataRole.UserRole),self.parent)
            self._identity_workers.add(worker)
            worker.succeeded.connect(lambda digest: QMessageBox.information(self.parent,'Vínculo verificado',f'Conteúdos conferidos e vinculados. SHA-256: {digest}'))
            worker.failed.connect(lambda message: QMessageBox.warning(self.parent,'Vínculo não criado',message))
            worker.finished.connect(lambda w=worker:self._identity_workers.discard(w)); worker.finished.connect(worker.deleteLater); worker.start()
        except Exception as exc: QMessageBox.warning(parent,'Vincular réplica',str(exc))

    def _retry_deletions(self, org, parent):
        try:
            count = self.deletions.retry_failed(org)
            if count:
                self._run_deletions()
            else:
                QMessageBox.information(parent, "Exclusões", "Nenhuma falha aguardando nova tentativa.")
        except Exception as exc:
            QMessageBox.warning(parent, "Exclusões", str(exc))

    def _select_deletions(self, organization_id, parent):
        try:
            mounts = self.service.list_mounts(organization_id)
            dialog = QDialog(parent)
            dialog.setWindowTitle("Selecionar réplicas remotas")
            layout = QVBoxLayout(dialog)
            layout.addWidget(QLabel("Selecione os arquivos remotos a excluir. A lixeira local não será alterada."))
            choices = QListWidget(dialog)
            for mount in mounts:
                for node in self.service.nodes(organization_id, mount.id):
                    if node.node_type != 'FILE' or node.status != 'ACTIVE': continue
                    item = QListWidgetItem(f"{mount.provider} · conta {mount.cloud_account_id} · {mount.logical_mount_name} · {node.logical_path} · ID {node.remote_id}")
                    item.setData(Qt.ItemDataRole.UserRole, node.id)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Unchecked)
                    choices.addItem(item)
            layout.addWidget(choices)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
            if dialog.exec() != QDialog.DialogCode.Accepted: return
            selected = [choices.item(i).data(Qt.ItemDataRole.UserRole) for i in range(choices.count())
                        if choices.item(i).checkState() == Qt.CheckState.Checked]
            if not selected: return
            if QMessageBox.question(parent, "Confirmar exclusão remota",
                f"Excluir {len(selected)} réplica(s) selecionada(s) nos respectivos provedores? A operação pode ser irreversível.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes: return
            self.deletions.request(organization_id, selected)
            self._run_deletions()
        except Exception as exc:
            QMessageBox.warning(parent, "Exclusão remota", str(exc))

    def _run_deletions(self):
        if self._delete_worker and self._delete_worker.isRunning(): return
        org = getattr(self.context.active_organization, 'id', None)
        if org is None: return
        try:
            key = (str(self.database.db_path.resolve()), org)
            active = self._deletion_workers.get(key)
            if active and active.isRunning(): return
            if key not in self._recovered_installations:
                self.deletions.recover(org)
                self._recovered_installations.add(key)
            if self.deletions.queue.next_replica_job(org) is None: return
            worker = MulticloudDeletionWorker(self.deletions, org, self.parent)
            self._delete_worker = worker
            self._deletion_workers[key] = worker
            worker.succeeded.connect(lambda count, o=org: self._deletions_done(o, count))
            worker.finished.connect(lambda: self._finish_deletions(key, worker))
            worker.finished.connect(worker.deleteLater)
            worker.start()
        except PermissionError:
            return

    def _finish_deletions(self, key, worker):
        if self._delete_worker is worker: self._delete_worker = None
        if self._deletion_workers.get(key) is worker: self._deletion_workers.pop(key, None)

    def _deletions_done(self, org, count):
        if not count or org != getattr(self.context.active_organization, 'id', None): return
        rows = self.deletions.results(org)
        labels = {'PENDING':'pendente', 'RUNNING':'em execução', 'COMPLETED':'excluída',
                  'RETRY':'falha temporária', 'UNCERTAIN':'resultado incerto; nova verificação pendente',
                  'ERROR':'falha; intervenção necessária'}
        lines = [f"{row['provider']} · conta {row['cloud_account_id']} · {row['remote_id']}: "
                 f"{labels.get(row['status'], row['status'])}" for row in rows]
        QMessageBox.information(self.parent, "Resultado das exclusões", "\n".join(lines))
        self.refresh()

    def _unmount(self,organization_id,mount_id,dialog):
        answer=QMessageBox.question(
            dialog,"Desmontar acervo",
            "Remover somente o espelho local? Nenhum arquivo remoto será excluído.",
        )
        if answer==QMessageBox.StandardButton.Yes:
            self.service.unmount(organization_id,mount_id);dialog.accept();self.refresh()

    def _reconcile(self,organization_id,collection_key):
        try:
            if any(worker.isRunning() for worker in self._plan_workers):
                QMessageBox.information(self.parent,"Plano multicloud","Aguarde o plano em execução terminar.")
                return
            plan,actions=self.reconciliation.build_plan(organization_id,collection_key)
            if not actions:
                QMessageBox.information(self.parent,"Plano multicloud","Nenhuma readequação segura foi proposta.");return
            lines="\n".join(f"• {item.reason} [{item.risk_level}]" for item in actions)
            answer=QMessageBox.question(
                self.parent,"Autorizar plano multicloud",
                f"Plano somente proposto; nada foi executado ainda.\n\n{lines}\n\nAutorizar estas ações?",
            )
            if answer!=QMessageBox.StandardButton.Yes:return
            self.reconciliation.authorize(organization_id,plan.id,[item.id for item in actions])
            self.view.set_remote_inventory_status("SYNCING","Executando plano autorizado…")
            worker=MulticloudReconciliationWorker(
                self.reconciliation,organization_id,plan.id,self.parent
            );self.plan_worker=worker
            self._plan_request+=1; request=self._plan_request
            self._plan_workers.add(worker)
            worker.succeeded.connect(lambda status,org=organization_id,req=request:self._plan_done(org,status,req))
            worker.failed.connect(lambda message,org=organization_id,req=request:self._scan_failed(message,org,req,"plan"))
            worker.finished.connect(lambda w=worker:self._plan_workers.discard(w))
            worker.finished.connect(worker.deleteLater);worker.start()
        except Exception as exc:QMessageBox.warning(self.parent,"Plano multicloud",str(exc))

    def _plan_done(self,organization_id,status,request):
        if request!=self._plan_request:return
        if organization_id!=getattr(self.context.active_organization,"id",None):return
        if status == "PARTIAL":
            QMessageBox.warning(self.parent,"Sincronização suspensa",
                "A sincronização foi suspensa por falha ou cancelamento. "
                "Consulte o plano e o histórico de auditoria antes de tentar novamente.")
        else:
            QMessageBox.information(self.parent,"Plano multicloud",f"Execução concluída: {status}.")
        self.refresh()

    def _browse(self,account_id,parent_id):
        try:
            org_id=self.context.active_organization.id
            self._browse_org_id=org_id
            provider=self.cloud_manager.provider_for_account(org_id,account_id)
            self._request+=1;request=self._request
            self._pending_browse[request]=(self.dialog,org_id,account_id,parent_id,self.dialog.browse_generation)
            worker=RemoteBrowseWorker(provider,parent_id,request,self.parent);self.browse_worker=worker
            self._browse_workers.add(worker)
            worker.succeeded.connect(lambda req,items,p=parent_id:self._browsed(req,p,items))
            worker.failed.connect(lambda req,msg:self._browse_failed(req,msg))
            worker.finished.connect(lambda w=worker:self._browse_workers.discard(w))
            worker.finished.connect(worker.deleteLater);worker.start()
        except Exception as exc:self.dialog.show_error(str(exc))
    def _browsed(self,request,parent_id,items):
        if not self._valid_browse(request):return
        self.dialog.populate(parent_id,items)
        if self._pending_browse:self.dialog.progress.show()
    def _browse_failed(self,request,message):
        if self._valid_browse(request):
            self.dialog.show_error(message)
            if self._pending_browse:self.dialog.progress.show()

    def _valid_browse(self,request):
        pending=self._pending_browse.pop(request,None)
        if not pending:return False
        dialog,org,account,_parent,generation=pending
        valid=(dialog is self.dialog and dialog.browse_active and generation==dialog.browse_generation and org==getattr(self.context.active_organization,"id",None)
               and account==getattr(dialog.account.currentData(),"id",None))
        self._pending_browse={key:value for key,value in self._pending_browse.items()
                              if self.dialog and value[:3]==(self.dialog,getattr(self.context.active_organization,"id",None),
                                             getattr(self.dialog.account.currentData(),"id",None)) and value[4]==self.dialog.browse_generation}
        if not valid and self.dialog and not self._pending_browse:self.dialog.progress.hide()
        return valid

    def _close_browse(self,dialog):
        self._pending_browse.clear()
        dialog.browse_active=False
        dialog.progress.hide()
        # Keep accepted values readable until mount() has consumed them.
    def _scan(self,mount_id,organization_id):
        if organization_id!=getattr(self.context.active_organization,"id",None):return
        self._scan_org_id=organization_id
        self._scan_request+=1;request=self._scan_request
        self.view.set_remote_inventory_status("SCANNING","Atualizando espelho…")
        worker=RemoteInventoryWorker(self.service,organization_id,mount_id,self.parent);self.scan_worker=worker
        self._scan_workers.add(worker)
        worker.succeeded.connect(lambda _count,org=organization_id,req=request:self._scan_done(org,req))
        worker.failed.connect(lambda message,org=organization_id,req=request:self._scan_failed(message,org,req))
        worker.finished.connect(lambda w=worker:self._scan_workers.discard(w))
        worker.finished.connect(worker.deleteLater);worker.start()
    def _scan_done(self,organization_id,request):
        if request==self._scan_request and organization_id==getattr(self.context.active_organization,"id",None):self.refresh()
    def _scan_failed(self,message,organization_id,request,kind="scan"):
        current=self._plan_request if kind=="plan" else self._scan_request
        if request!=current or organization_id!=getattr(self.context.active_organization,"id",None):return
        self.view.set_remote_inventory_status("ERROR",message)
        QMessageBox.warning(self.parent,"Acervo remoto",message)
    def refresh(self):
        try:
            org_id=self.context.active_organization.id
            if org_id!=self._last_org:
                self._last_org=org_id
                self._scan_request+=1;self._plan_request+=1
                for worker in (*self._scan_workers,*self._plan_workers):worker.requestInterruption()
            if self.dialog and self._browse_org_id is not None and self._browse_org_id!=org_id:
                self._close_browse(self.dialog);self.dialog.reject()
            mounts=self.service.list_mounts(org_id)
            nodes={mount.id:self.service.nodes(org_id,mount.id) for mount in mounts}
            self.view.set_remote_mounts(mounts,nodes)
            self.view.set_remote_inventory_status("ACTIVE",f"{len(mounts)} montagem(ns)")
        except PermissionError:self.view.set_remote_mounts([],{});self.view.set_remote_inventory_status("HIDDEN","")

    def shutdown(self):
        self._delete_timer.stop()
        for worker in tuple(self._identity_workers): worker.wait()
        if self._delete_worker and self._delete_worker.isRunning(): self._delete_worker.wait()
        for worker in (*self._browse_workers,*self._scan_workers,*self._plan_workers):
            if worker is not None and worker.isRunning():worker.requestInterruption();worker.wait(5000)
