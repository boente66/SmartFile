from __future__ import annotations

from datetime import datetime, timezone, timedelta

from app.cloud.cloud_models import CloudJobStatus, CloudOperation, SyncJob
from app.database.database import Database
from app.services.audit_service import AuditService


class CloudJobQueue:
    def __init__(self, database: Database):
        self.database = database
        self.on_queued = None

    def enqueue(self, document_id: int, operation: str, provider: str, *, actor=None,
                organization_id=None, cloud_account_id=None, mount_id=None, remote_id=None,
                held=False) -> SyncJob:
        if cloud_account_id is not None:
            link = self.database.fetch_one('''SELECT l.* FROM document_cloud_links l
                JOIN documents d ON d.id=l.document_id AND d.organization_id=l.organization_id
                AND d.public_uuid=l.document_uuid
                JOIN cloud_accounts a ON a.id=l.cloud_account_id AND a.organization_id=l.organization_id
                AND a.provider=l.provider WHERE l.document_id=? AND l.organization_id=?
                AND l.cloud_account_id=? AND l.mount_id=? AND l.remote_id=? AND l.provider=?
                AND l.status='VERIFIED' ''',
                (document_id,organization_id,cloud_account_id,mount_id,remote_id,provider))
            if link is None:
                raise ValueError('Réplica não vinculada ao documento e à organização.')
            if not held and self.database.fetch_one('''SELECT 1 FROM document_sync_event_jobs ej
                JOIN sync_jobs j ON j.id=ej.job_id JOIN document_sync_events e ON e.id=ej.event_id
                WHERE e.organization_id=? AND e.document_id=? AND e.status IN ('PENDING','RUNNING','SUSPENDED','CONFLICT')
                  AND j.cloud_account_id=? AND j.remote_id=? LIMIT 1''',
                (organization_id,document_id,cloud_account_id,remote_id)):
                raise ValueError('Existe uma operação documental pendente para esta réplica.')
        existing = self.database.fetch_one(
            """
            SELECT * FROM sync_jobs WHERE document_id = ? AND operation = ?
                AND status IN ('PENDING', 'RETRY', 'RUNNING')
                AND cloud_account_id IS ? AND remote_id IS ? ORDER BY id DESC LIMIT 1
            """,
            (document_id, operation, cloud_account_id, remote_id),
        )
        if existing:
            if held:
                raise ValueError('Já existe um trabalho pendente para esta réplica.')
            if self.on_queued: self.on_queued()
            return self._job(existing)
        now = self._now()
        cursor = self.database.execute_query(
            """
            INSERT INTO sync_jobs (
                document_id, operation, provider, status, attempts, created_at, updated_at, actor_json,
                organization_id, cloud_account_id, mount_id, remote_id
            ) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)
            """,
            (document_id, operation, provider, 'HELD' if held else 'PENDING', now, now, AuditService.serialize_actor(actor),
             organization_id,cloud_account_id,mount_id,remote_id),
        )
        job = self.get(cursor.lastrowid)
        if self.on_queued and not held: self.on_queued()
        return job

    def next_pending(self, organization_id: int | None = None) -> SyncJob | None:
        if organization_id is None:
            row = self.database.fetch_one(
                """SELECT * FROM sync_jobs WHERE status IN ('PENDING', 'RETRY')
                   ORDER BY attempts, created_at, id LIMIT 1"""
            )
        else:
            row = self.database.fetch_one(
                """SELECT j.* FROM sync_jobs j JOIN documents d ON d.id=j.document_id
                   WHERE j.status IN ('PENDING','RETRY') AND d.organization_id=?
                   ORDER BY j.attempts,j.created_at,j.id LIMIT 1""",
                (organization_id,),
            )
        return self._job(row) if row else None

    def mark_running(self, job_id: int) -> None:
        self._update(job_id, "RUNNING", None, increment=True)

    def complete(self, job_id: int) -> None:
        self._update(job_id, "COMPLETED", None)

    def retry(self, job_id: int, error: str) -> None:
        job = self.get(job_id)
        self._update(job_id, "ERROR" if job.attempts >= 5 else "RETRY", error)

    def enqueue_replica_delete(self, organization_id, node, actor=None):
        """Persist an explicit remote deletion, independent of any local document."""
        now = self._now()
        with self.database.transaction() as conn:
            conn.execute("""INSERT OR IGNORE INTO cloud_deletion_tombstones
                (organization_id,cloud_account_id,provider,mount_id,remote_id,collection_key,logical_path,document_uuid,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)""", (organization_id, node['cloud_account_id'], node['provider'],
                node['mount_id'], node['remote_id'], node['collection_key'], node['logical_path'],
                node['linked_document_uuid'] if 'linked_document_uuid' in node.keys() else None, now, now))
            existing = conn.execute("""SELECT id,status FROM sync_jobs WHERE organization_id=? AND cloud_account_id=?
                AND provider=? AND remote_id=? AND operation='DELETE_REPLICA'
                AND status IN ('PENDING','RUNNING','RETRY','UNCERTAIN','COMPLETED','ERROR')""",
                (organization_id, node['cloud_account_id'], node['provider'], node['remote_id'])).fetchone()
            if existing:
                if existing['status'] == 'COMPLETED':
                    conn.execute("""UPDATE cloud_deletion_tombstones SET status='COMPLETED',updated_at=?
                        WHERE organization_id=? AND cloud_account_id=? AND provider=? AND remote_id=?""",
                        (now, organization_id, node['cloud_account_id'], node['provider'], node['remote_id']))
                return existing['id']
            cursor = conn.execute("""INSERT INTO sync_jobs(document_id,operation,provider,status,attempts,
                created_at,updated_at,actor_json,organization_id,cloud_account_id,mount_id,remote_id)
                VALUES(NULL,'DELETE_REPLICA',?,'PENDING',0,?,?,?,?,?,?,?)""",
                (node['provider'], now, now, AuditService.serialize_actor(actor), organization_id,
                 node['cloud_account_id'], node['mount_id'], node['remote_id']))
            return cursor.lastrowid

    def recover_replica_jobs(self, organization_id):
        self.database.execute_query("""UPDATE sync_jobs SET status='UNCERTAIN',next_attempt_at=NULL,updated_at=?
            WHERE organization_id=? AND operation='DELETE_REPLICA' AND status='RUNNING'""",
            (self._now(), organization_id))

    def retry_replica_failures(self, organization_id):
        return self.database.execute_query("""UPDATE sync_jobs SET status='UNCERTAIN',
            next_attempt_at=NULL,last_error=NULL,updated_at=? WHERE organization_id=?
            AND operation='DELETE_REPLICA' AND status='ERROR'""",
            (self._now(), organization_id)).rowcount

    def next_replica_job(self, organization_id):
        return self.database.fetch_one("""SELECT * FROM sync_jobs WHERE organization_id=?
            AND operation='DELETE_REPLICA' AND status IN ('PENDING','RETRY','UNCERTAIN')
            AND (next_attempt_at IS NULL OR next_attempt_at<=?) ORDER BY created_at,id LIMIT 1""",
            (organization_id, self._now()))

    def replica_failure(self, job, status, error):
        delay = min(3600, 5 * 2 ** min(job['attempts'], 10))
        when = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()
        self.database.execute_query("""UPDATE sync_jobs SET status=?,last_error=?,next_attempt_at=?,updated_at=?
            WHERE id=? AND organization_id=?""", (status, str(error)[:500], when if status != 'ERROR' else None,
            self._now(), job['id'], job['organization_id']))

    def get(self, job_id: int) -> SyncJob:
        row = self.database.fetch_one("SELECT * FROM sync_jobs WHERE id = ?", (job_id,))
        if row is None:
            raise ValueError("Job de sincronização não encontrado.")
        return self._job(row)

    def pending_count(self, organization_id: int | None = None) -> int:
        if organization_id is None:
            row = self.database.fetch_one(
                "SELECT COUNT(*) AS total FROM sync_jobs WHERE status IN ('PENDING', 'RETRY', 'RUNNING')"
            )
        else:
            row = self.database.fetch_one(
                """SELECT COUNT(*) AS total FROM sync_jobs j JOIN documents d ON d.id=j.document_id
                   WHERE j.status IN ('PENDING','RETRY','RUNNING') AND d.organization_id=?""",
                (organization_id,),
            )
        return int(row["total"])

    def _update(self, job_id: int, status: str, error: str | None, increment: bool = False) -> None:
        self.database.execute_query(
            """
            UPDATE sync_jobs SET status = ?, last_error = ?, updated_at = ?,
                attempts = attempts + ? WHERE id = ?
            """,
            (status, error, self._now(), int(increment), job_id),
        )

    @staticmethod
    def _job(row) -> SyncJob:
        return SyncJob(
            id=row["id"], document_id=row["document_id"], operation=row["operation"],
            provider=row["provider"], status=row["status"], attempts=row["attempts"],
            last_error=row["last_error"], created_at=row["created_at"], updated_at=row["updated_at"],
            organization_id=row['organization_id'],cloud_account_id=row['cloud_account_id'],
            mount_id=row['mount_id'],remote_id=row['remote_id'],
        )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()
