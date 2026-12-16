from __future__ import annotations
from app.database.migrations import CURRENT_SCHEMA_VERSION

from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.auth.session_context import SessionContext
from app.cloud.cloud_models import RemoteItemType,RemoteMetadata
from app.database.database import Database
from app.models.registration_request import RegistrationRequest
from app.services.auth_service import AuthService
from app.services.multicloud_reconciliation_service import MulticloudReconciliationService
from app.services.organization_feature_service import OrganizationFeatureService
from app.services.remote_inventory_service import RemoteInventoryService
from app.services.document_delivery_service import DocumentDeliveryService
from app.views.sidebar_view import SidebarView
from PyQt6.QtWidgets import QApplication


class FakeProvider:
    def __init__(self,root_name,tree):self.root_name=root_name;self.tree=tree;self.writes=[]
    def get_metadata(self,remote_id):
        return RemoteMetadata(remote_id,self.root_name,item_type=RemoteItemType.FOLDER)
    def list_children(self,parent_id=None):return list(self.tree.get(parent_id,[]))
    def download(self,remote_id,destination):destination.write_bytes(b"same-content");return destination
    def upload(self,request):
        self.writes.append((request.remote_name,request.remote_parent_id))
        return RemoteMetadata("uploaded",request.remote_name,size=request.local_path.stat().st_size,item_type=RemoteItemType.FILE)


class FakeCloudManager:
    def __init__(self,accounts,providers):self.accounts=accounts;self.providers=providers
    def account(self,account_id,organization_id):
        value=self.accounts[account_id]
        if value.organization_id!=organization_id:raise PermissionError("Conta de outra organização")
        return value
    def provider_for_account(self,organization_id,account_id,**_):
        self.account(account_id,organization_id);return self.providers[account_id]


def setup_personal(tmp_path):
    database=Database(str(tmp_path/"smartfile.db"));context=SessionContext()
    AuthService(database,context).register_first_user(RegistrationRequest(
        display_name="Pessoa",username="pessoa",email="pessoa@example.com",
        password="Senha#Segura1",password_confirmation="Senha#Segura1",
        template_code="PERSONAL",organization_name="Casa",
    ))
    org=context.active_organization;now=datetime.now(timezone.utc).isoformat()
    ids=[]
    for provider in ("ONEDRIVE","GOOGLE_DRIVE"):
        cursor=database.execute_query(
            """INSERT INTO cloud_accounts
               (organization_id,provider,email,display_name,access_token,refresh_token,
                status,created_at) VALUES (?,?,?,?,?,?,?,?)""",
            (org.id,provider,f"{provider}@example.com",provider,"TOKEN_STORE","TOKEN_STORE","ACTIVE",now),
        );ids.append(cursor.lastrowid)
    accounts={item:SimpleNamespace(id=item,organization_id=org.id,provider=provider)
              for item,provider in zip(ids,("ONEDRIVE","GOOGLE_DRIVE"))}
    return database,context,accounts,ids


def file(remote_id,name,hash_value,size=12):
    return RemoteMetadata(remote_id,name,size=size,item_type=RemoteItemType.FILE,
                          provider_hash=hash_value)


def test_profile_matrix_excludes_business_and_multicloud(tmp_path):
    policy=OrganizationFeatureService()
    assert policy.for_profile("PERSONAL").has("multicloud_workspace")
    assert policy.for_profile("STUDENT").has("multicloud_workspace")
    assert not policy.for_profile("BUSINESS").has("multicloud_workspace")
    assert not policy.for_profile("EMPTY").has("multicloud_workspace")
    assert not policy.for_profile("PERSONAL").has("document_requests")


def test_non_business_hides_delivery_route_and_service_rejects_it(tmp_path):
    database,context,_accounts,_ids=setup_personal(tmp_path)
    app=QApplication.instance() or QApplication([])
    sidebar=SidebarView();features=OrganizationFeatureService(database).for_organization(
        context.active_organization
    );sidebar.apply_profile_features(features)
    assert sidebar._buttons["deliveries"].isHidden()
    with pytest.raises(PermissionError):
        DocumentDeliveryService(database,context)._require(
            context.active_organization.id,"delivery.view"
        )
    sidebar.close();assert app is not None


def test_mount_and_scan_are_metadata_only_and_group_candidate_replicas(tmp_path):
    database,context,accounts,ids=setup_personal(tmp_path)
    providers={
        ids[0]:FakeProvider("Arquivo A",{"root-a":[file("a1","prova.pdf","sha")]}),
        ids[1]:FakeProvider("Arquivo B",{"root-b":[file("b1","prova.pdf","sha")]}),
    }
    service=RemoteInventoryService(database,FakeCloudManager(accounts,providers),context)
    first=service.mount(context.active_organization.id,ids[0],"ONEDRIVE","root-a","A","A",collection_key="estudos")
    second=service.mount(context.active_organization.id,ids[1],"GOOGLE_DRIVE","root-b","B","B",collection_key="estudos")
    before=database.fetch_one("SELECT COUNT(*) total FROM documents")["total"]
    assert service.scan(context.active_organization.id,first.id)==1
    assert service.scan(context.active_organization.id,second.id)==1
    after=database.fetch_one("SELECT COUNT(*) total FROM documents")["total"]
    logical=service.logical.objects(context.active_organization.id,"estudos")
    assert before==after==0
    assert len(logical)==1 and logical[0].identity_state=="CANDIDATE_MATCH"
    assert providers[ids[0]].writes==providers[ids[1]].writes==[]
    assert service.unmount(context.active_organization.id,first.id)
    assert providers[ids[0]].writes==[]


def test_cross_provider_hashes_remain_unverified(tmp_path):
    database,context,accounts,ids=setup_personal(tmp_path)
    providers={ids[0]:FakeProvider("A",{"a":[file("a1","igual.pdf","one")]}),
               ids[1]:FakeProvider("B",{"b":[file("b1","igual.pdf","two")]})}
    service=RemoteInventoryService(database,FakeCloudManager(accounts,providers),context)
    for account_id,provider,root in ((ids[0],"ONEDRIVE","a"),(ids[1],"GOOGLE_DRIVE","b")):
        mount=service.mount(context.active_organization.id,account_id,provider,root,root,root,collection_key="c")
        service.scan(context.active_organization.id,mount.id)
    assert service.logical.objects(context.active_organization.id,"c")[0].identity_state=="CANDIDATE_MATCH"


def test_plan_never_executes_before_explicit_authorization(tmp_path):
    database,context,accounts,ids=setup_personal(tmp_path)
    providers={ids[0]:FakeProvider("A",{"a":[file("a1","only.pdf","one")]}),
               ids[1]:FakeProvider("B",{"b":[]})}
    manager=FakeCloudManager(accounts,providers)
    inventory=RemoteInventoryService(database,manager,context)
    mounts=[]
    for account_id,provider,root in ((ids[0],"ONEDRIVE","a"),(ids[1],"GOOGLE_DRIVE","b")):
        mount=inventory.mount(context.active_organization.id,account_id,provider,root,root,root,collection_key="c")
        inventory.scan(context.active_organization.id,mount.id);mounts.append(mount)
    reconcile=MulticloudReconciliationService(database,manager,context)
    plan,actions=reconcile.build_plan(context.active_organization.id,"c")
    assert len(actions)==1 and providers[ids[1]].writes==[]
    with pytest.raises(Exception):reconcile.execute(context.active_organization.id,plan.id)
    reconcile.authorize(context.active_organization.id,plan.id,[actions[0].id])
    assert reconcile.execute(context.active_organization.id,plan.id)=="COMPLETED"
    assert providers[ids[1]].writes==[("only.pdf","b")]
    assert not list(database.temp_dir.glob("multicloud-*.part"))


def test_reconciliation_creates_missing_parent_after_authorization(tmp_path):
    database,context,accounts,ids=setup_personal(tmp_path)
    class FolderProvider(FakeProvider):
        def ensure_folder(self,name,parent_id=None):
            result=RemoteMetadata(f'{parent_id}/{name}',name,item_type=RemoteItemType.FOLDER)
            self.tree.setdefault(parent_id,[]).append(result)
            self.writes.append(('folder',name,parent_id))
            return result
    folder=RemoteMetadata('sub','Pasta',item_type=RemoteItemType.FOLDER)
    providers={ids[0]:FolderProvider('A',{'a':[folder],'sub':[file('a1','doc.pdf','one')]}),
               ids[1]:FolderProvider('B',{'b':[]})}
    manager=FakeCloudManager(accounts,providers)
    inventory=RemoteInventoryService(database,manager,context)
    org=context.active_organization.id
    for account,kind,root in ((ids[0],'ONEDRIVE','a'),(ids[1],'GOOGLE_DRIVE','b')):
        mount=inventory.mount(org,account,kind,root,root,root,collection_key='c')
        inventory.scan(org,mount.id)
    service=MulticloudReconciliationService(database,manager,context)
    plan,actions=service.build_plan(org,'c')
    assert len(actions)==1 and providers[ids[1]].writes==[]
    service.authorize(org,plan.id,[actions[0].id])
    assert service.execute(org,plan.id)=='COMPLETED'
    assert providers[ids[1]].writes==[('folder','Pasta','b'),('doc.pdf','b/Pasta')]


def test_reconciliation_stops_after_first_failure_and_records_actor(tmp_path):
    database,context,accounts,ids=setup_personal(tmp_path)
    class FailingProvider(FakeProvider):
        def upload(self,request):
            self.writes.append(request.remote_name)
            raise RuntimeError('Falha de conexão')
    providers={ids[0]:FakeProvider('A',{'a':[file('a1','a.pdf','x'),file('a2','b.pdf','y')]}),
               ids[1]:FailingProvider('B',{'b':[]})}
    manager=FakeCloudManager(accounts,providers)
    inventory=RemoteInventoryService(database,manager,context)
    org=context.active_organization.id
    for account,kind,root in ((ids[0],'ONEDRIVE','a'),(ids[1],'GOOGLE_DRIVE','b')):
        mount=inventory.mount(org,account,kind,root,root,root,collection_key='c')
        inventory.scan(org,mount.id)
    service=MulticloudReconciliationService(database,manager,context)
    plan,actions=service.build_plan(org,'c')
    assert len(actions)==2
    service.authorize(org,plan.id,[item.id for item in actions])
    assert service.execute(org,plan.id)=='PARTIAL'
    assert len(providers[ids[1]].writes)==1
    assert [item.status for item in service.plans.actions(plan.id,org)]==['ERROR','AUTHORIZED']
    event=database.fetch_one("SELECT * FROM audit_log WHERE action='MULTICLOUD_RECONCILIATION_FAILED' AND organization_id=?",(org,))
    assert event['user_id']==context.current_user.id


def test_schema_21_upgrades_without_reapplying_cloud_migration(tmp_path):
    from app.database.migrations import CURRENT_SCHEMA_VERSION
    path=tmp_path/"upgrade.db";database=Database(str(path))
    database.execute_query("PRAGMA user_version=21");database.close()
    migrated=Database(str(path))
    assert migrated.fetch_one("PRAGMA user_version")[0]== CURRENT_SCHEMA_VERSION
    assert migrated.fetch_one("SELECT 1 FROM sqlite_master WHERE name='remote_mounts'")


def test_schema_26_upgrade_creates_document_events(tmp_path):
    path=tmp_path/'upgrade26.db'
    database=Database(str(path))
    database.execute_query('DROP TABLE document_sync_event_jobs')
    database.execute_query('DROP TABLE document_sync_events')
    database.execute_query('PRAGMA user_version=26')
    database.close()
    upgraded=Database(str(path))
    assert upgraded.fetch_one('PRAGMA user_version')[0] == CURRENT_SCHEMA_VERSION
    assert upgraded.fetch_one("SELECT 1 FROM sqlite_master WHERE name='document_sync_events'")
    assert upgraded.fetch_one("SELECT 1 FROM sqlite_master WHERE name='document_sync_event_jobs'")


def test_provider_hashes_are_not_compared_across_clouds():
    from types import SimpleNamespace
    from app.repositories.multicloud_repository import LogicalCloudRepository
    def node(provider, digest, kind='FILE', size=12):
        return SimpleNamespace(provider=provider, provider_hash=digest, node_type=kind, size=size)
    assert LogicalCloudRepository._identity([node('drive', 'abc'), node('dropbox', 'abc')]) == 'CANDIDATE_MATCH'
    assert LogicalCloudRepository._identity([node('drive', 'abc'), node('dropbox', 'xyz')]) == 'CANDIDATE_MATCH'
    assert LogicalCloudRepository._identity([node('drive', 'abc'), node('drive', 'xyz')]) == 'DIVERGED'
    assert LogicalCloudRepository._identity([node('drive', 'abc'), node('drive', 'abc', kind='FOLDER')]) == 'DIVERGED'


def test_plan_does_not_choose_between_unverified_replicas():
    from types import SimpleNamespace
    service = MulticloudReconciliationService.__new__(MulticloudReconciliationService)
    service._require = lambda *_: None
    service.mounts = SimpleNamespace(list_for_organization=lambda _: [
        SimpleNamespace(id=1, collection_key='c', status='ACTIVE'),
        SimpleNamespace(id=2, collection_key='c', status='ACTIVE'),
        SimpleNamespace(id=3, collection_key='c', status='ACTIVE')])
    service.logical = SimpleNamespace(
        objects=lambda *_: [SimpleNamespace(id=10, identity_state='CANDIDATE_MATCH')],
        replicas=lambda *_: [SimpleNamespace(mount_id=1), SimpleNamespace(mount_id=2)])
    actions = []
    service.plans = SimpleNamespace(
        create_plan=lambda value: SimpleNamespace(id=9),
        actions=lambda *_: actions,
        add_action=actions.append)
    _, result = service.build_plan(1, 'c')
    assert result == []


def test_uncertain_delete_does_not_repeat_when_replica_still_exists(tmp_path):
    from app.cloud.cloud_provider import CloudOfflineError
    from app.services.multicloud_deletion_service import MulticloudDeletionService
    database,context,accounts,ids=setup_personal(tmp_path)
    class OfflineDeleteProvider(FakeProvider):
        calls=0
        def delete(self,remote_id):
            self.calls+=1
            raise CloudOfflineError('resposta perdida')
        def get_metadata(self,remote_id):
            if remote_id=='a': return super().get_metadata(remote_id)
            return file(remote_id,'doc.pdf','new-version')
    provider=OfflineDeleteProvider('A',{'a':[file('a1','doc.pdf','old-version')]})
    manager=FakeCloudManager(accounts,{ids[0]:provider})
    inventory=RemoteInventoryService(database,manager,context)
    org=context.active_organization.id
    mount=inventory.mount(org,ids[0],'ONEDRIVE','a','a','a',collection_key='c')
    inventory.scan(org,mount.id)
    service=MulticloudDeletionService(database,manager,context)
    job=service.request(org,[inventory.nodes(org,mount.id)[0].id])[0]
    service.process_due(org)
    database.execute_query('UPDATE sync_jobs SET next_attempt_at=NULL WHERE id=?',(job,))
    service.process_due(org)
    row=database.fetch_one('SELECT * FROM sync_jobs WHERE id=?',(job,))
    assert row['status']=='ERROR' and provider.calls==1
    assert 'nova autorização' in row['last_error']


def test_rename_rejects_stale_document_version(tmp_path):
    from app.errors.persistence_exceptions import InvalidDocumentError
    from app.services.document_service import DocumentService
    database,context,_,_=setup_personal(tmp_path)
    org=context.active_organization.id
    cursor=database.execute_query('''INSERT INTO documents(name,original_name,path,managed,extension,file_type,
        checksum,created_at,updated_at,organization_id) VALUES (?,?,?,?,?,?,?,?,?,?)''',
        ('doc.pdf','doc.pdf',str(tmp_path/'doc.pdf'),0,'.pdf','PDF','a'*64,'2026','2026',org))
    service=DocumentService(database=database,session_context=context)
    original=service.get_document(cursor.lastrowid)
    service.rename_document(cursor.lastrowid,'primeiro.pdf',expected_updated_at=original.updated_at)
    with pytest.raises(InvalidDocumentError,match='alterado por outra operação'):
        service.rename_document(cursor.lastrowid,'segundo.pdf',expected_updated_at=original.updated_at)
    assert service.get_document(cursor.lastrowid).name=='primeiro.pdf'


def test_queue_uses_each_linked_account_independently(tmp_path):
    from app.cloud.cloud_sync_service import CloudSyncService
    database,context,accounts,ids=setup_personal(tmp_path)
    org=context.active_organization.id
    cursor=database.execute_query('''INSERT INTO documents(name,original_name,path,managed,extension,file_type,
        checksum,created_at,updated_at,organization_id) VALUES (?,?,?,?,?,?,?,?,?,?)''',
        ('novo.pdf','novo.pdf',str(tmp_path/'doc.pdf'),0,'.pdf','PDF','a'*64,'2026','2026',org))
    document=database.fetch_one('SELECT public_uuid FROM documents WHERE id=?',(cursor.lastrowid,))
    class RenameProvider(FakeProvider):
        def __init__(self,root,remote):
            super().__init__(root,{root:[RemoteMetadata(remote,'antigo.pdf',size=12,version='v1',item_type=RemoteItemType.FILE)]})
            self.remote=remote;self.name='antigo.pdf';self.version='v1'
        def get_metadata(self,remote_id):
            if remote_id!=self.remote:return super().get_metadata(remote_id)
            return RemoteMetadata(remote_id,self.name,size=12,version=self.version,item_type=RemoteItemType.FILE)
        def rename(self,remote_id,name):
            self.writes.append((remote_id,name));self.name=name;self.version='v2'
            return self.get_metadata(remote_id)
    providers={ids[0]:RenameProvider('a','a1'),ids[1]:RenameProvider('b','b1')}
    manager=FakeCloudManager(accounts,providers);inventory=RemoteInventoryService(database,manager,context)
    mounts=[]
    for account,kind,root in ((ids[0],'ONEDRIVE','a'),(ids[1],'GOOGLE_DRIVE','b')):
        mount=inventory.mount(org,account,kind,root,root,root,collection_key='c');mounts.append(mount)
        inventory.scan(org,mount.id)
        database.execute_query('''INSERT INTO document_cloud_links(organization_id,document_id,document_uuid,
            cloud_account_id,provider,mount_id,remote_id,verified_sha256,remote_version,verified_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',(org,cursor.lastrowid,document['public_uuid'],account,kind,mount.id,
            'a1' if root=='a' else 'b1','a'*64,'v1','2026'))
    sync=CloudSyncService(database,manager,context)
    actor=sync.audit.capture(org)
    jobs=[sync.queue.enqueue(cursor.lastrowid,'RENAME',kind,actor=actor,organization_id=org,
          cloud_account_id=account,mount_id=mount.id,remote_id=remote)
          for account,kind,mount,remote in ((ids[0],'ONEDRIVE',mounts[0],'a1'),(ids[1],'GOOGLE_DRIVE',mounts[1],'b1'))]
    assert jobs[0].id != jobs[1].id
    sync.process_next(org);sync.process_next(org)
    assert providers[ids[0]].writes==[('a1','novo.pdf')]
    assert providers[ids[1]].writes==[('b1','novo.pdf')]
    assert all(sync.queue.get(job.id).status=='COMPLETED' for job in jobs)
    with pytest.raises(ValueError,match='não vinculada'):
        sync.queue.enqueue(cursor.lastrowid,'RENAME','GOOGLE_DRIVE',actor=actor,organization_id=org+1,
                           cloud_account_id=ids[1],mount_id=mounts[1].id,remote_id='b1')


def test_document_event_persists_jobs_actor_and_serializes_concurrent_requests(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from app.services.document_sync_event_service import DocumentSyncEventService
    from app.services.audit_service import AuditService
    database,context,accounts,ids=setup_personal(tmp_path)
    org=context.active_organization.id
    cursor=database.execute_query('''INSERT INTO documents(name,original_name,path,managed,extension,file_type,
        checksum,created_at,updated_at,organization_id) VALUES (?,?,?,?,?,?,?,?,?,?)''',
        ('doc.pdf','doc.pdf',str(tmp_path/'doc.pdf'),0,'.pdf','PDF','a'*64,'2026','version-1',org))
    document=database.fetch_one('SELECT public_uuid FROM documents WHERE id=?',(cursor.lastrowid,))
    manager=FakeCloudManager(accounts,{ids[0]:FakeProvider('A',{'a':[file('a1','doc.pdf','x')]}),
                                       ids[1]:FakeProvider('B',{'b':[file('b1','doc.pdf','x')]})})
    inventory=RemoteInventoryService(database,manager,context)
    for account,kind,root,remote in ((ids[0],'ONEDRIVE','a','a1'),(ids[1],'GOOGLE_DRIVE','b','b1')):
        mount=inventory.mount(org,account,kind,root,root,root,collection_key='c')
        inventory.scan(org,mount.id)
        database.execute_query('''INSERT INTO document_cloud_links(organization_id,document_id,document_uuid,
            cloud_account_id,provider,mount_id,remote_id,verified_sha256,remote_version,verified_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)''',(org,cursor.lastrowid,document['public_uuid'],account,kind,mount.id,
            remote,'a'*64,'v1','2026'))
    from app.cloud.cloud_job_queue import CloudJobQueue
    class FailingQueue(CloudJobQueue):
        calls=0
        def enqueue(self,*args,**kwargs):
            self.calls+=1
            if self.calls==2: raise RuntimeError('falha ao registrar destino')
            return super().enqueue(*args,**kwargs)
    with pytest.raises(RuntimeError,match='falha ao registrar destino'):
        DocumentSyncEventService(database,context,FailingQueue(database)).create(
            org,cursor.lastrowid,'RENAME',expected_version='version-1',
            previous_state={'name':'doc.pdf'},requested_change={'name':'novo.pdf'})
    assert database.fetch_one('SELECT COUNT(*) n FROM document_sync_events')['n']==0
    assert database.fetch_one('SELECT COUNT(*) n FROM sync_jobs')['n']==0
    second=Database(str(database.db_path))
    def create(db):
        try:
            return DocumentSyncEventService(db,context).create(org,cursor.lastrowid,'RENAME',
                expected_version='version-1',previous_state={'name':'doc.pdf'},requested_change={'name':'novo.pdf'})
        except Exception as exc:
            return exc
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(create,(database,second)))
    assert sum(isinstance(item,str) for item in results)==1
    assert sum(isinstance(item,Exception) for item in results)==1
    event=database.fetch_one('SELECT * FROM document_sync_events')
    assert event['document_uuid']==document['public_uuid'] and event['organization_id']==org
    assert AuditService.deserialize_actor(event['actor_json']).user_id==context.current_user.id
    jobs=database.fetch_all('''SELECT j.* FROM sync_jobs j JOIN document_sync_event_jobs ej ON ej.job_id=j.id
        WHERE ej.event_id=?''',(event['id'],))
    assert len(jobs)==2 and {j['cloud_account_id'] for j in jobs}==set(ids)
    assert all(j['status']=='HELD' for j in jobs)
    with pytest.raises(Exception):
        DocumentSyncEventService(database,context).create(org+1,cursor.lastrowid,'RENAME',
            expected_version='version-1',previous_state={},requested_change={})
    second.close();database.close()
    reopened=Database(str(tmp_path/'smartfile.db'))
    assert reopened.fetch_one('SELECT event_uuid FROM document_sync_events')['event_uuid']==event['event_uuid']
    assert reopened.fetch_one('SELECT COUNT(*) n FROM document_sync_event_jobs')['n']==2


def test_replica_deletion_partial_retry_uncertain_and_tombstone(tmp_path):
    from app.cloud.cloud_provider import CloudOfflineError, CloudResourceNotFoundError
    from app.services.multicloud_deletion_service import MulticloudDeletionService
    database, context, accounts, ids = setup_personal(tmp_path)
    class DeletionProvider(FakeProvider):
        def __init__(self, root_name, tree, fail_after=False):
            super().__init__(root_name, tree); self.exists = True; self.fail_after = fail_after; self.calls = 0
        def delete(self, remote_id):
            self.calls += 1; self.exists = False
            if self.fail_after: raise CloudOfflineError('resposta perdida')
        def get_metadata(self, remote_id):
            if remote_id in ('a', 'b'): return super().get_metadata(remote_id)
            if not self.exists: raise CloudResourceNotFoundError('ausente')
            return file(remote_id, 'doc.pdf', 'x')
    providers = {ids[0]: DeletionProvider('A', {'a': [file('a1', 'doc.pdf', 'x')]}),
                 ids[1]: DeletionProvider('B', {'b': [file('b1', 'doc.pdf', 'x')]}, True)}
    manager = FakeCloudManager(accounts, providers)
    inventory = RemoteInventoryService(database, manager, context)
    mounts = []
    for account, name, root in ((ids[0], 'ONEDRIVE', 'a'), (ids[1], 'GOOGLE_DRIVE', 'b')):
        mount = inventory.mount(context.active_organization.id, account, name, root, root, root, collection_key='c')
        inventory.scan(context.active_organization.id, mount.id); mounts.append(mount)
    org = context.active_organization.id
    nodes = [inventory.nodes(org, mount.id)[0].id for mount in mounts]
    service = MulticloudDeletionService(database, manager, context)
    jobs = service.request(org, nodes)
    assert service.request(org, nodes) == jobs
    assert service.process_due(org) == 2
    rows = {row['cloud_account_id']: row for row in service.results(org)}
    assert rows[ids[0]]['status'] == 'COMPLETED'
    assert rows[ids[1]]['status'] == 'UNCERTAIN'
    database.execute_query('UPDATE sync_jobs SET next_attempt_at=NULL WHERE id=?', (jobs[1],))
    assert service.process_due(org) == 1
    assert providers[ids[1]].calls == 1
    assert all(row['status'] == 'COMPLETED' for row in service.results(org))
    assert database.fetch_one('SELECT count(*) n FROM cloud_deletion_tombstones')['n'] == 2
    actions = {row['action'] for row in database.fetch_all(
        "SELECT action FROM audit_log WHERE organization_id=?", (org,))}
    assert {'MULTICLOUD_DELETE_REQUESTED', 'MULTICLOUD_DELETE_FAILED', 'MULTICLOUD_DELETE_COMPLETED'} <= actions
    database.close()


@pytest.mark.parametrize('offline_index', [0, 1])
def test_deletion_works_per_account_and_recovers_after_restart(tmp_path, offline_index):
    from app.cloud.cloud_provider import CloudOfflineError, CloudResourceNotFoundError
    from app.services.multicloud_deletion_service import MulticloudDeletionService
    database, context, accounts, ids = setup_personal(tmp_path)
    class Provider(FakeProvider):
        def __init__(self, root, remote):
            super().__init__(root, {root: [file(remote, 'doc.pdf', 'x')]})
            self.online = True; self.exists = True; self.deletes = 0
        def delete(self, remote):
            if not self.online: raise CloudOfflineError('offline')
            self.deletes += 1; self.exists = False
        def get_metadata(self, remote):
            if remote in ('a', 'b'): return super().get_metadata(remote)
            if not self.online: raise CloudOfflineError('offline')
            if not self.exists: raise CloudResourceNotFoundError('missing')
            return file(remote, 'doc.pdf', 'x')
    providers = {ids[0]: Provider('a', 'a1'), ids[1]: Provider('b', 'b1')}
    manager = FakeCloudManager(accounts, providers); inventory = RemoteInventoryService(database, manager, context)
    org = context.active_organization.id; nodes = []
    for account, kind, root in ((ids[0], 'ONEDRIVE', 'a'), (ids[1], 'GOOGLE_DRIVE', 'b')):
        mount = inventory.mount(org, account, kind, root, root, root, collection_key='c')
        inventory.scan(org, mount.id); nodes.append(inventory.nodes(org, mount.id)[0].id)
    service = MulticloudDeletionService(database, manager, context)
    with pytest.raises(PermissionError): service.request(org + 1, nodes)
    jobs = service.request(org, nodes)
    providers[ids[offline_index]].online = False
    assert service.process_due(org) == 2
    rows = {r['cloud_account_id']: r for r in service.results(org)}
    assert rows[ids[offline_index]]['status'] == 'UNCERTAIN'
    assert rows[ids[1 - offline_index]]['status'] == 'COMPLETED'
    stats = {r['id']: r for r in service.account_status(org)}
    assert stats[ids[offline_index]]['last_success'] is None
    assert stats[ids[1 - offline_index]]['last_success'] is not None
    # Simulate a process interrupted while the request was in flight.
    database.execute_query("UPDATE sync_jobs SET status='RUNNING' WHERE id=?", (jobs[offline_index],))
    reopened = MulticloudDeletionService(database, manager, context)
    reopened.recover(org)
    providers[ids[offline_index]].online = True
    assert reopened.process_due(org) == 1
    rows = {row['cloud_account_id']: row for row in reopened.results(org)}
    assert rows[ids[offline_index]]['status'] == 'ERROR'
    assert 'nova autorização' in rows[ids[offline_index]]['last_error']
    assert rows[ids[1 - offline_index]]['status'] == 'COMPLETED'
    assert providers[ids[offline_index]].deletes == 0
    assert providers[ids[1 - offline_index]].deletes == 1
    database.close()


def test_tombstone_blocks_previously_authorized_replication(tmp_path):
    database, context, accounts, ids = setup_personal(tmp_path)
    providers = {ids[0]: FakeProvider('A', {'a': [file('a1', 'only.pdf', 'one')]}),
                 ids[1]: FakeProvider('B', {'b': []})}
    manager = FakeCloudManager(accounts, providers)
    inventory = RemoteInventoryService(database, manager, context); mounts = []
    org = context.active_organization.id
    for account, provider, root in ((ids[0], 'ONEDRIVE', 'a'), (ids[1], 'GOOGLE_DRIVE', 'b')):
        mount = inventory.mount(org, account, provider, root, root, root, collection_key='c')
        inventory.scan(org, mount.id); mounts.append(mount)
    service = MulticloudReconciliationService(database, manager, context)
    plan, actions = service.build_plan(org, 'c'); assert len(actions) == 1
    service.authorize(org, plan.id, [actions[0].id])
    database.execute_query('''INSERT INTO cloud_deletion_tombstones
        (organization_id,cloud_account_id,provider,mount_id,remote_id,collection_key,logical_path,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?,?)''', (org, ids[1], 'GOOGLE_DRIVE', mounts[1].id, 'deleted-id', 'c', 'only.pdf', '2026', '2026'))
    assert service.execute(org, plan.id) == 'PARTIAL'
    assert providers[ids[1]].writes == []
    _, new_actions = service.build_plan(org, 'c')
    assert new_actions == []
    database.close()


def test_migration_24_preserves_existing_sync_jobs(tmp_path):
    from app.database.migrations import CURRENT_SCHEMA_VERSION
    from app.cloud.cloud_job_queue import CloudJobQueue
    database, context, _, _ = setup_personal(tmp_path)
    org = context.active_organization.id
    cursor = database.execute_query('''INSERT INTO documents
        (name,original_name,path,managed,extension,file_type,checksum,created_at,updated_at,organization_id)
        VALUES ('old.pdf','old.pdf','/tmp/old.pdf',0,'.pdf','PDF','hash','2026','2026',?)''', (org,))
    job = CloudJobQueue(database).enqueue(cursor.lastrowid, 'UPLOAD', 'ONEDRIVE')
    conn = database.connect()
    conn.execute('PRAGMA foreign_keys=OFF')
    conn.execute('DROP TABLE cloud_deletion_tombstones')
    conn.execute('ALTER TABLE sync_jobs RENAME TO sync_jobs_new')
    conn.execute('''CREATE TABLE sync_jobs (actor_json TEXT,id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER NOT NULL,operation TEXT NOT NULL,provider TEXT NOT NULL,status TEXT NOT NULL,
        attempts INTEGER NOT NULL,last_error TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,
        FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE)''')
    conn.execute('''INSERT INTO sync_jobs SELECT actor_json,id,document_id,operation,provider,status,
        attempts,last_error,created_at,updated_at FROM sync_jobs_new''')
    conn.execute('DROP TABLE sync_jobs_new')
    conn.execute('CREATE INDEX idx_sync_jobs_status ON sync_jobs(status,created_at)')
    conn.execute('CREATE INDEX idx_sync_jobs_document ON sync_jobs(document_id)')
    conn.execute('PRAGMA user_version=24'); conn.execute('PRAGMA foreign_keys=ON')
    database.close()
    upgraded = Database(str(tmp_path / 'smartfile.db'))
    assert upgraded.fetch_one('PRAGMA user_version')[0] == CURRENT_SCHEMA_VERSION
    assert CloudJobQueue(upgraded).get(job.id).document_id == cursor.lastrowid
    assert upgraded.fetch_all('PRAGMA foreign_key_check') == []
    upgraded.close()


def test_same_remote_item_in_two_mounts_creates_one_delete_job(tmp_path):
    from app.cloud.cloud_job_queue import CloudJobQueue
    database, context, _, ids = setup_personal(tmp_path)
    org = context.active_organization.id
    queue = CloudJobQueue(database)
    first = dict(cloud_account_id=ids[0], provider='ONEDRIVE', mount_id=10,
                 remote_id='same-id', collection_key='c', logical_path='folder/a.pdf')
    second = dict(first, mount_id=11, logical_path='a.pdf')
    assert queue.enqueue_replica_delete(org, first) == queue.enqueue_replica_delete(org, second)
    assert database.fetch_one("SELECT COUNT(*) n FROM sync_jobs WHERE operation='DELETE_REPLICA'")['n'] == 1
    assert database.fetch_one('SELECT COUNT(*) n FROM cloud_deletion_tombstones')['n'] == 2
    database.close()


def test_completed_deletion_is_not_recreated_after_inventory_refresh(tmp_path):
    from app.services.multicloud_deletion_service import MulticloudDeletionService
    database, context, accounts, ids = setup_personal(tmp_path)
    class Provider(FakeProvider):
        def delete(self, remote):
            for key in self.tree:
                self.tree[key] = [item for item in self.tree[key] if item.remote_id != remote]
    providers = {ids[0]: Provider('A', {'a': [file('a1','doc.pdf','x')]}),
                 ids[1]: Provider('B', {'b': [file('b1','doc.pdf','x')]})}
    manager = FakeCloudManager(accounts, providers); org = context.active_organization.id
    inventory = RemoteInventoryService(database, manager, context); mounts = []
    for account, kind, root in ((ids[0], 'ONEDRIVE', 'a'), (ids[1], 'GOOGLE_DRIVE', 'b')):
        mount = inventory.mount(org, account, kind, root, root, root, collection_key='c')
        inventory.scan(org, mount.id); mounts.append(mount)
    deletion = MulticloudDeletionService(database, manager, context)
    deletion.request(org, [inventory.nodes(org, mounts[1].id)[0].id])
    assert deletion.process_due(org) == 1
    inventory.scan(org, mounts[1].id)
    _, actions = MulticloudReconciliationService(database, manager, context).build_plan(org, 'c')
    assert actions == []
    assert providers[ids[1]].writes == []
    database.close()


def test_explicit_link_requires_matching_stable_bytes_and_organization(tmp_path):
    import hashlib
    from app.services.document_cloud_identity_service import DocumentCloudIdentityService
    database, context, accounts, ids = setup_personal(tmp_path)
    org = context.active_organization.id
    content = b'local verified content'; local = tmp_path / 'verified.pdf'; local.write_bytes(content)
    cursor = database.execute_query('''INSERT INTO documents(name,original_name,path,managed,extension,file_type,
        checksum,created_at,updated_at,organization_id) VALUES (?,?,?,?,?,?,?,?,?,?)''',
        ('verified.pdf','verified.pdf',str(local),0,'.pdf','PDF',hashlib.sha256(content).hexdigest(),'2026','2026',org))
    class Provider(FakeProvider):
        payload = content
        version = 'v1'
        def get_metadata(self, remote_id):
            if remote_id == 'root': return super().get_metadata(remote_id)
            return RemoteMetadata(remote_id, 'remote.pdf', size=len(self.payload), version=self.version,
                                  item_type=RemoteItemType.FILE)
        def download(self, remote_id, destination): destination.write_bytes(self.payload)
    provider = Provider('root', {'root':[file('remote-1','remote.pdf','provider-hash',len(content))]})
    manager=FakeCloudManager(accounts,{ids[0]:provider}); inventory=RemoteInventoryService(database,manager,context)
    mount=inventory.mount(org,ids[0],'ONEDRIVE','root','root','root',collection_key='c')
    inventory.scan(org,mount.id); node=inventory.nodes(org,mount.id)[0]
    service=DocumentCloudIdentityService(database,manager,context)
    with pytest.raises(PermissionError): service.link_verified(org+1,cursor.lastrowid,node.id)
    provider.payload=b'different content here'
    with pytest.raises(ValueError,match='diferentes'): service.link_verified(org,cursor.lastrowid,node.id)
    assert not database.fetch_all('SELECT * FROM document_cloud_links')
    provider.payload=content
    assert service.link_verified(org,cursor.lastrowid,node.id)==hashlib.sha256(content).hexdigest()
    row=database.fetch_one('SELECT * FROM document_cloud_links')
    from app.services.document_service import DocumentService
    document_service=DocumentService(database=database,session_context=context)
    replicas=document_service.document_replicas(cursor.lastrowid)
    assert len(replicas)==1 and replicas[0]['remote_id']=='remote-1'
    assert replicas[0]['sync_state']=='Verificada'
    database.execute_query("UPDATE remote_catalog_nodes SET version='v2' WHERE id=?",(node.id,))
    assert document_service.document_replicas(cursor.lastrowid)[0]['sync_state']=='Conflito ou versão não verificada'
    from app.errors.persistence_exceptions import InvalidDocumentError
    with pytest.raises(InvalidDocumentError,match='réplica divergente'):
        document_service.rename_document(cursor.lastrowid,'alterado.pdf')
    with pytest.raises(InvalidDocumentError,match='réplica divergente'):
        document_service.delete_document(cursor.lastrowid)
    database.execute_query("UPDATE remote_catalog_nodes SET version='v1' WHERE id=?",(node.id,))
    second=Provider('root2',{'root2':[file('remote-2','outra-copia.pdf','hash',len(content))]})
    def second_metadata(remote_id):
        if remote_id=='root2':
            return RemoteMetadata('root2','root2',item_type=RemoteItemType.FOLDER)
        return RemoteMetadata(remote_id,'outra-copia.pdf',size=len(content),version='v1',item_type=RemoteItemType.FILE)
    second.get_metadata=second_metadata
    manager.providers[ids[1]]=second
    second_mount=inventory.mount(org,ids[1],'GOOGLE_DRIVE','root2','root2','root2',collection_key='c')
    inventory.scan(org,second_mount.id)
    second_node=inventory.nodes(org,second_mount.id)[0]
    service.link_verified(org,cursor.lastrowid,second_node.id)
    assert len(document_service.document_replicas(cursor.lastrowid))==2
    assert database.fetch_one('SELECT COUNT(*) n FROM documents WHERE organization_id=?',(org,))['n']==1
    old_metadata=provider.get_metadata; calls=[]
    def changing_metadata(remote_id):
        value=old_metadata(remote_id); calls.append(remote_id)
        if len(calls)==2:
            return RemoteMetadata(remote_id,'remote.pdf',size=len(content),version='v2',item_type=RemoteItemType.FILE)
        return value
    provider.get_metadata=changing_metadata
    with pytest.raises(ValueError,match='mudou durante'): service.link_verified(org,cursor.lastrowid,node.id)
    provider.get_metadata=old_metadata
    assert database.fetch_one('SELECT remote_version FROM document_cloud_links')['remote_version']=='v1'
    assert row['organization_id']==org and row['document_id']==cursor.lastrowid and row['remote_id']=='remote-1'
    assert not list(database.temp_dir.glob('smartfile-identity-*'))
    database.execute_query('''INSERT INTO cloud_deletion_tombstones
        (organization_id,cloud_account_id,provider,mount_id,remote_id,collection_key,logical_path,document_uuid,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?,?,?)''', (org,ids[1],'GOOGLE_DRIVE',333,'deleted','c','remote.pdf',row['document_uuid'],'2026','2026'))
    reconcile=MulticloudReconciliationService(database,manager,context)
    target=SimpleNamespace(id=333)
    assert reconcile._deleted_target(org,target,'c','remote.pdf',ids[0],'ONEDRIVE','remote-1')
    assert reconcile._deleted_target(org,target,'c','remote.pdf',ids[0],'ONEDRIVE','unverified-id')
    other = database.execute_query('''INSERT INTO documents(name,original_name,path,managed,extension,file_type,
        checksum,created_at,updated_at,organization_id) VALUES (?,?,?,?,?,?,?,?,?,?)''',
        ('other.pdf','other.pdf',str(tmp_path / 'other.pdf'),0,'.pdf','PDF',hashlib.sha256(content).hexdigest(),'2026','2026',org))
    other_uuid = database.fetch_one('SELECT public_uuid FROM documents WHERE id=?', (other.lastrowid,))['public_uuid']
    database.execute_query('''INSERT INTO remote_catalog_nodes(organization_id,mount_id,cloud_account_id,
        provider,remote_id,logical_path,node_type,name,size,version,discovered_at,last_seen_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''', (org,mount.id,ids[0],'ONEDRIVE','unrelated-id','remote.pdf',
        'FILE','remote.pdf',len(content),'v2','2026','2026'))
    database.execute_query('''INSERT INTO document_cloud_links(organization_id,document_id,document_uuid,
        cloud_account_id,provider,mount_id,remote_id,verified_sha256,remote_version,verified_at)
        VALUES(?,?,?,?,?,?,?,?,?,?)''', (org,other.lastrowid,other_uuid,ids[0],'ONEDRIVE',mount.id,
        'unrelated-id',hashlib.sha256(content).hexdigest(),'v2','2026'))
    assert not reconcile._deleted_target(org,target,'c','remote.pdf',ids[0],'ONEDRIVE','unrelated-id')
    database.execute_query("UPDATE remote_catalog_nodes SET version='changed' WHERE remote_id='unrelated-id'")
    assert reconcile._deleted_target(org,target,'c','remote.pdf',ids[0],'ONEDRIVE','unrelated-id')
    database.close()


def test_account_sync_timestamp_updates_only_without_pending_errors(tmp_path):
    from app.cloud.cloud_sync_service import CloudSyncService
    database, context, accounts, ids = setup_personal(tmp_path)
    org=context.active_organization.id
    manager=FakeCloudManager(accounts,{})
    manager.settings=lambda _: SimpleNamespace(cloud_account_id=ids[0], sync_mode='ONEDRIVE')
    service=CloudSyncService(database,manager,context)
    service.finish_account_sync(org,ids[0])
    first=database.fetch_one('SELECT last_success FROM cloud_account_sync_state WHERE organization_id=? AND cloud_account_id=?',(org,ids[0]))['last_success']
    database.execute_query("UPDATE cloud_account_sync_state SET last_success='2000' WHERE organization_id=? AND cloud_account_id=?",(org,ids[0]))
    document=database.execute_query('''INSERT INTO documents(name,original_name,path,managed,extension,file_type,
        checksum,created_at,updated_at,organization_id) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        ('pending.pdf','pending.pdf','/pending.pdf',0,'.pdf','PDF','hash','2026','2026',org)).lastrowid
    database.execute_query("""INSERT INTO sync_jobs(document_id,operation,provider,status,attempts,created_at,updated_at)
        VALUES(?,'UPLOAD','ONEDRIVE','ERROR',1,'2026','2026')""",(document,))
    service.finish_account_sync(org,ids[0])
    assert database.fetch_one('SELECT last_success FROM cloud_account_sync_state WHERE organization_id=? AND cloud_account_id=?',(org,ids[0]))['last_success']=='2000'
    assert first != '2000'
    assert not database.fetch_one('SELECT last_success FROM cloud_account_sync_state WHERE organization_id=? AND cloud_account_id=?',(org,ids[1]))
    with pytest.raises(Exception): service.finish_account_sync(org,ids[1])
    database.close()


def test_schema_25_migration_preserves_tombstones(tmp_path):
    from app.database.migrations import CURRENT_SCHEMA_VERSION
    database,context,accounts,ids=setup_personal(tmp_path);org=context.active_organization.id
    database.execute_query('''INSERT INTO cloud_deletion_tombstones(organization_id,cloud_account_id,provider,
        mount_id,remote_id,collection_key,logical_path,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)''',
        (org,ids[0],'ONEDRIVE',7,'r','c','doc.pdf','2026','2026'))
    conn=database.connect()
    conn.execute('DROP TABLE document_cloud_links')
    conn.execute('DROP TABLE cloud_account_sync_state')
    conn.execute('ALTER TABLE cloud_deletion_tombstones DROP COLUMN document_uuid')
    conn.execute('PRAGMA user_version=25')
    database.close()
    upgraded=Database(str(tmp_path / 'smartfile.db'))
    assert upgraded.fetch_one('PRAGMA user_version')[0] == CURRENT_SCHEMA_VERSION
    row=upgraded.fetch_one('SELECT remote_id,document_uuid FROM cloud_deletion_tombstones')
    assert row['remote_id']=='r' and row['document_uuid'] is None
    assert upgraded.fetch_all('PRAGMA foreign_key_check')==[]
    upgraded.close()


def test_abandoned_identity_temporary_files_are_removed_at_startup(tmp_path):
    from app.services.document_cloud_identity_service import cleanup_abandoned_identity_files
    root=tmp_path/'temp'; root.mkdir()
    abandoned=root/'smartfile-identity-stale'; abandoned.mkdir(); (abandoned/'remote').write_bytes(b'plain')
    (root/'unrelated').write_bytes(b'keep')
    cleanup_abandoned_identity_files(root)
    assert not abandoned.exists()
    assert (root/'unrelated').read_bytes()==b'keep'


def test_worker_records_account_success_only_after_completed_sync():
    from app.workers.cloud_sync_worker import CloudSyncWorker
    class Queue:
        def pending_count(self, _org): return 0
        def next_pending(self, _org): return None
    class Service:
        queue=Queue(); fail=True; finished=[]
        def begin_account_sync(self, _org): return 7
        def finish_account_sync(self, org, account): self.finished.append((org,account))
        def sync_changes(self, _org, _progress):
            if self.fail: raise RuntimeError('offline')
            return 0
        def mark_pending_documents_failed(self, _org, _message): pass
    service=Service(); worker=CloudSyncWorker(service,1)
    worker._run_sync(); assert service.finished==[]
    service.fail=False; worker._run_sync(); assert service.finished==[(1,7)]


def test_replication_rejects_stale_verified_remote_version_before_write(tmp_path):
    from app.errors.multicloud_exceptions import ReplicaConflictError
    source={'mount_id':1,'cloud_account_id':1,'provider':'ONEDRIVE','remote_id':'a',
            'logical_path':'file.pdf','logical_name':'file.pdf','size':12}
    class DB:
        temp_dir=tmp_path
        def fetch_one(self, sql, _params):
            if 'document_cloud_links' in sql and 'verified_sha256' in sql:
                return {'verified_sha256':'expected','remote_version':'old'}
            return None
    class Source:
        def get_metadata(self, _id): return RemoteMetadata('a','file.pdf',version='new')
    class Target:
        writes=[]
    class Manager:
        def provider_for_account(self,_org,account,**_kw): return Source() if account==1 else target_provider
    target_provider=Target()
    service=MulticloudReconciliationService.__new__(MulticloudReconciliationService)
    service.database=DB(); service.cloud_manager=Manager()
    service.plans=SimpleNamespace(replica_detail=lambda *_: source)
    service.mounts=SimpleNamespace(find=lambda *_: SimpleNamespace(id=2,cloud_account_id=2,collection_key='c'))
    action=SimpleNamespace(source_replica_id=1,target_mount_id=2,target_parent_remote_id='root')
    with pytest.raises(ReplicaConflictError,match='versão'): service._replicate(1,action)
    assert target_provider.writes==[]


def test_remote_workspace_exposes_explicit_link_action():
    from app.views.remote_workspace_dialog import RemoteWorkspaceDialog
    app=QApplication.instance() or QApplication([])
    dialog=RemoteWorkspaceDialog([]); calls=[]
    dialog.link_requested.connect(lambda: calls.append(True))
    dialog.link.click()
    assert calls==[True]
    dialog.accept(); assert app is not None
