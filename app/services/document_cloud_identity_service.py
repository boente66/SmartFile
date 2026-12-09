"""Explicitly link a local document to remote bytes verified with SHA-256."""
from __future__ import annotations

import hashlib
import shutil
import tempfile
from pathlib import Path

from app.services.audit_service import AuditService
from app.services.organization_feature_service import OrganizationFeatureService


def cleanup_abandoned_identity_files(temp_dir):
    """Call only under the installation lock, before starting workers."""
    temp_dir = Path(temp_dir)
    if not temp_dir.is_dir() or temp_dir.is_symlink(): return
    for directory in temp_dir.glob('smartfile-identity-*'):
        if directory.is_dir() and not directory.is_symlink():
            shutil.rmtree(directory)


class DocumentCloudIdentityService:
    def __init__(self, database, manager, context):
        self.database, self.manager, self.context = database, manager, context
        self.audit = AuditService(database, context)
        self.features = OrganizationFeatureService(database)

    def link_verified(self, organization_id, document_id, node_id):
        organization = getattr(self.context, 'active_organization', None)
        if organization is None or organization.id != organization_id:
            raise PermissionError('Ative a organização do documento.')
        self.features.require(organization, 'multicloud_workspace')
        self.context.require_permission('cloud.sync')
        self.context.require_permission('document.update')
        actor_id = getattr(getattr(self.context, 'current_user', None), 'id', None)
        if actor_id is None: raise PermissionError('Usuário autenticado obrigatório.')
        document = self.database.fetch_one('''SELECT * FROM documents WHERE id=?
            AND organization_id=? AND status='ACTIVE' ''', (document_id, organization_id))
        node = self.database.fetch_one('''SELECT * FROM remote_catalog_nodes WHERE id=?
            AND organization_id=? AND status='ACTIVE' AND node_type='FILE' ''', (node_id, organization_id))
        if not document or not node or not document['public_uuid']:
            raise ValueError('Documento ou réplica inválida para esta organização.')
        if str(node['mime_type'] or '').startswith('application/vnd.google-apps.'):
            raise ValueError('Documentos nativos precisam ser exportados antes da comparação.')
        if self.database.fetch_one('''SELECT 1 FROM cloud_deletion_tombstones WHERE organization_id=?
            AND cloud_account_id=? AND provider=? AND remote_id=?''',
            (organization_id,node['cloud_account_id'],node['provider'],node['remote_id'])):
            raise ValueError('A réplica possui exclusão registrada.')
        path = Path(document['storage_path'] or document['path'])
        local_hash = self._sha256(path)
        if local_hash != str(document['checksum'] or '').lower():
            raise ValueError('O conteúdo local diverge do catálogo; atualize-o antes de vincular.')
        provider = self.manager.provider_for_account(organization_id, node['cloud_account_id'], permission='cloud.sync')
        before = provider.get_metadata(node['remote_id'])
        if not before.version and not before.modified_at:
            raise ValueError('O provedor não informa versão para verificar a estabilidade da réplica.')
        with tempfile.TemporaryDirectory(prefix='smartfile-identity-', dir=self.database.temp_dir) as directory:
            temp = Path(directory) / 'remote'
            provider.download(node['remote_id'], temp)
            remote_hash = self._sha256(temp)
        after = provider.get_metadata(node['remote_id'])
        if before.version != after.version or before.size != after.size or before.modified_at != after.modified_at:
            raise ValueError('A réplica mudou durante a verificação; tente novamente.')
        if remote_hash != local_hash or self._sha256(path) != local_hash:
            raise ValueError('Os conteúdos local e remoto são diferentes ou mudaram durante a verificação.')
        if (getattr(getattr(self.context, 'active_organization', None), 'id', None) != organization_id
                or getattr(getattr(self.context, 'current_user', None), 'id', None) != actor_id):
            raise PermissionError('A sessão mudou durante a verificação.')
        self.context.require_permission('cloud.sync')
        self.context.require_permission('document.update')
        actor = self.audit.capture(organization_id)
        with self.database.transaction() as conn:
            current = conn.execute('SELECT checksum,public_uuid,status FROM documents WHERE id=? AND organization_id=?',
                                   (document_id, organization_id)).fetchone()
            if not current or current['status'] != 'ACTIVE' or current['checksum'] != local_hash or current['public_uuid'] != document['public_uuid']:
                raise ValueError('O documento mudou durante a verificação.')
            if conn.execute('''SELECT 1 FROM cloud_deletion_tombstones WHERE organization_id=?
                AND cloud_account_id=? AND provider=? AND remote_id=?''',
                (organization_id,node['cloud_account_id'],node['provider'],node['remote_id'])).fetchone():
                raise ValueError('A réplica possui exclusão registrada.')
            existing = conn.execute('''SELECT document_id FROM document_cloud_links
                WHERE organization_id=? AND cloud_account_id=? AND provider=? AND remote_id=?''',
                (organization_id,node['cloud_account_id'],node['provider'],node['remote_id'])).fetchone()
            if existing and existing['document_id'] != document_id:
                raise ValueError('A réplica já está vinculada a outro documento.')
            updated = conn.execute('''UPDATE remote_catalog_nodes SET version=?, modified_at=?
                WHERE id=? AND organization_id=? AND cloud_account_id=? AND remote_id=? AND status='ACTIVE' ''',
                (after.version, after.modified_at, node_id, organization_id, node['cloud_account_id'], node['remote_id']))
            if updated.rowcount != 1:
                raise ValueError('A réplica saiu do catálogo durante a verificação.')
            conn.execute('''INSERT INTO document_cloud_links(organization_id,document_id,document_uuid,
                cloud_account_id,provider,mount_id,remote_id,verified_sha256,remote_version,verified_at)
                VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(organization_id,cloud_account_id,provider,remote_id)
                DO UPDATE SET verified_sha256=excluded.verified_sha256,remote_version=excluded.remote_version,
                verified_at=excluded.verified_at,status='VERIFIED' ''',
                (organization_id, document_id, document['public_uuid'], node['cloud_account_id'], node['provider'],
                 node['mount_id'], node['remote_id'], local_hash, after.version or after.modified_at, self._now()))
            self.audit.record('MULTICLOUD_REPLICA_LINKED', organization_id=organization_id, actor=actor,
                target_type='document', target_id=document_id, details={'account_id':node['cloud_account_id'],
                'provider':node['provider'], 'mount_id':node['mount_id'], 'remote_id':node['remote_id']},
                sha256_after=local_hash)
        return local_hash

    @staticmethod
    def _sha256(path):
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _now():
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()
