from __future__ import annotations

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


def test_schema_21_upgrades_without_reapplying_cloud_migration(tmp_path):
    path=tmp_path/"upgrade.db";database=Database(str(path))
    database.execute_query("PRAGMA user_version=21");database.close()
    migrated=Database(str(path))
    assert migrated.fetch_one("PRAGMA user_version")[0]==25
    assert migrated.fetch_one("SELECT 1 FROM sqlite_master WHERE name='remote_mounts'")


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
    assert all(row['status'] == 'COMPLETED' for row in reopened.results(org))
    assert all(provider.deletes == 1 for provider in providers.values())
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
    assert upgraded.fetch_one('PRAGMA user_version')[0] == 25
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
