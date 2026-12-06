"""Explicit, durable per-replica deletion through the existing cloud job queue."""
from __future__ import annotations

from app.cloud.cloud_job_queue import CloudJobQueue
from app.cloud.cloud_provider import (CloudAuthenticationError, CloudOfflineError,
    CloudPermissionDeniedError, CloudRateLimitError, CloudResourceNotFoundError)
from app.services.audit_service import AuditService
from app.services.organization_feature_service import OrganizationFeatureService


class MulticloudDeletionService:
    def __init__(self, database, manager, context):
        self.database, self.manager, self.context = database, manager, context
        self.queue = CloudJobQueue(database)
        self.audit = AuditService(database, context)
        self.features = OrganizationFeatureService(database)

    def _require(self, org):
        active = getattr(self.context, 'active_organization', None)
        if active is None or active.id != org:
            raise PermissionError('Ative a organização da operação.')
        self.features.require(active, 'multicloud_workspace')
        self.context.require_permission('cloud.sync')
        self.context.require_permission('document.delete')

    def request(self, org, node_ids):
        self._require(org)
        ids = list(dict.fromkeys(node_ids))
        if not ids:
            raise ValueError('Selecione pelo menos uma réplica.')
        actor = self.audit.capture(org)
        jobs = []
        with self.database.transaction() as conn:
            for node_id in ids:
                node = conn.execute('''SELECT n.*,m.collection_key,
                    (SELECT l.document_uuid FROM document_cloud_links l WHERE l.organization_id=n.organization_id
                     AND l.cloud_account_id=n.cloud_account_id AND l.provider=n.provider
                     AND l.remote_id=n.remote_id AND l.status='VERIFIED' LIMIT 1) AS linked_document_uuid
                    FROM remote_catalog_nodes n
                    JOIN remote_mounts m ON m.id=n.mount_id AND m.organization_id=n.organization_id
                    WHERE n.id=? AND n.organization_id=? AND n.status='ACTIVE' AND n.node_type='FILE' ''',
                    (node_id, org)).fetchone()
                if node is None:
                    raise ValueError('Réplica indisponível ou de outra organização.')
                jobs.append(self.queue.enqueue_replica_delete(org, node, actor))
                self.audit.record('MULTICLOUD_DELETE_REQUESTED', organization_id=org, actor=actor,
                    target_type='cloud_replica', target_id=node_id,
                    details={'account_id': node['cloud_account_id'], 'provider': node['provider'],
                             'mount_id': node['mount_id'], 'remote_id': node['remote_id']})
        return jobs

    def recover(self, org):
        self._require(org)
        self.queue.recover_replica_jobs(org)

    def process_due(self, org, *, limit=100):
        self._require(org)
        processed = 0
        while processed < limit:
            job = self.queue.next_replica_job(org)
            if job is None: break
            self._process(job)
            processed += 1
        return processed

    def _process(self, job):
        org = job['organization_id']
        prior_status = job['status']
        claimed = self.database.execute_query("""UPDATE sync_jobs SET status='RUNNING',
            attempts=attempts+1,updated_at=? WHERE id=? AND organization_id=? AND status=?""",
            (self.queue._now(), job['id'], org, prior_status)).rowcount
        if not claimed:
            return
        try:
            provider = self.manager.provider_for_account(org, job['cloud_account_id'], permission='cloud.sync')
            if prior_status == 'UNCERTAIN':
                try:
                    provider.get_metadata(job['remote_id'])
                except CloudResourceNotFoundError:
                    self._complete(job)
                    return
                # A presença não prova que a versão atual seja a mesma que o
                # usuário autorizou excluir. Não repita uma exclusão incerta.
                self._fail(job, 'ERROR', RuntimeError(
                    'Resultado da exclusão incerto: a réplica ainda existe. '
                    'Verifique sua versão e solicite nova autorização.'
                ))
                return
            try:
                provider.delete(job['remote_id'])
            except CloudResourceNotFoundError:
                # Already absent is success only for this explicitly selected remote ID.
                pass
            self._complete(job)
        except (CloudOfflineError, CloudRateLimitError, TimeoutError, OSError) as exc:
            # The request may have reached the provider. Check before repeating it.
            self._fail(job, 'UNCERTAIN', exc)
        except (CloudAuthenticationError, CloudPermissionDeniedError) as exc:
            self._fail(job, 'ERROR', exc)
        except Exception as exc:
            self._fail(job, 'ERROR', exc)

    def _fail(self, job, status, exc):
        with self.database.transaction():
            self.queue.replica_failure(job, status, exc)
            self.audit.record('MULTICLOUD_DELETE_FAILED', organization_id=job['organization_id'],
                actor=AuditService.deserialize_actor(job['actor_json']), target_type='cloud_replica',
                details={'account_id': job['cloud_account_id'], 'provider': job['provider'],
                         'mount_id': job['mount_id'], 'remote_id': job['remote_id'],
                         'status': status, 'error': str(exc)[:500]})

    def _complete(self, job):
        now = self.queue._now()
        with self.database.transaction() as conn:
            conn.execute("UPDATE sync_jobs SET status='COMPLETED',last_error=NULL,next_attempt_at=NULL,updated_at=? WHERE id=? AND organization_id=?",
                (now, job['id'], job['organization_id']))
            conn.execute("""UPDATE cloud_deletion_tombstones SET status='COMPLETED',updated_at=?
                WHERE organization_id=? AND cloud_account_id=? AND provider=? AND remote_id=?""",
                (now, job['organization_id'], job['cloud_account_id'], job['provider'], job['remote_id']))
            conn.execute("""UPDATE remote_catalog_nodes SET status='MISSING' WHERE organization_id=?
                AND cloud_account_id=? AND provider=? AND remote_id=?""",
                (job['organization_id'], job['cloud_account_id'], job['provider'], job['remote_id']))
            self.audit.record('MULTICLOUD_DELETE_COMPLETED', organization_id=job['organization_id'],
                actor=AuditService.deserialize_actor(job['actor_json']), target_type='cloud_replica',
                details={'account_id': job['cloud_account_id'], 'provider': job['provider'],
                         'mount_id': job['mount_id'], 'remote_id': job['remote_id']})

    def account_status(self, org):
        self._require(org)
        return self.database.fetch_all("""SELECT a.id, a.provider, a.display_name, a.status,
            SUM(CASE WHEN j.status IN ('PENDING','RUNNING','RETRY','UNCERTAIN') THEN 1 ELSE 0 END) AS pending,
            SUM(CASE WHEN j.status='ERROR' THEN 1 ELSE 0 END) AS errors,
            MAX(CASE WHEN j.status='COMPLETED' THEN j.updated_at END) AS last_success,
            MAX(s.last_success) AS last_sync
            FROM cloud_accounts a LEFT JOIN cloud_account_sync_state s
                ON s.organization_id=a.organization_id AND s.cloud_account_id=a.id
            LEFT JOIN sync_jobs j ON j.organization_id=a.organization_id
                AND j.cloud_account_id=a.id AND j.operation='DELETE_REPLICA'
            WHERE a.organization_id=? GROUP BY a.id ORDER BY a.provider,a.id""", (org,))

    def retry_failed(self, org):
        self._require(org)
        return self.queue.retry_replica_failures(org)

    def results(self, org):
        self._require(org)
        return self.database.fetch_all("""SELECT id,provider,cloud_account_id,mount_id,remote_id,status,
            last_error,updated_at FROM sync_jobs WHERE organization_id=? AND operation='DELETE_REPLICA'
            ORDER BY id DESC""", (org,))
