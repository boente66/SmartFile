"""Persistent document operations and their existing per-replica queue jobs."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from app.cloud.cloud_job_queue import CloudJobQueue
from app.errors.persistence_exceptions import InvalidDocumentError
from app.services.audit_service import AuditService


class DocumentSyncEventService:
    def __init__(self, database, context, queue=None):
        self.database = database
        self.context = context
        self.queue = queue or CloudJobQueue(database)
        self.audit = AuditService(database, context)

    def create(self, organization_id, document_id, operation, *, expected_version,
               previous_state, requested_change):
        permissions = {'RENAME': 'document.update', 'MOVE': 'document.update',
                       'UPLOAD': 'document.update', 'DELETE': 'document.delete'}
        if operation not in permissions:
            raise ValueError('Operação documental não suportada.')
        self.context.require_organization_permission(organization_id, permissions[operation])
        self.context.require_organization_permission(organization_id, 'cloud.sync')
        if getattr(getattr(self.context, 'active_organization', None), 'id', None) != organization_id:
            raise PermissionError('Ative a organização do documento.')
        if not isinstance(previous_state, dict) or not previous_state or not isinstance(requested_change, dict) or not requested_change:
            raise ValueError('Os estados do evento devem ser objetos.')
        if not expected_version:
            raise ValueError('A versão esperada é obrigatória.')
        actor = self.audit.capture(organization_id)
        if actor.user_id is None:
            raise PermissionError('Usuário autenticado obrigatório.')
        event_uuid = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        try:
            with self.database.transaction() as conn:
                document = conn.execute('''SELECT * FROM documents WHERE id=? AND organization_id=?
                    AND status='ACTIVE' ''', (document_id, organization_id)).fetchone()
                if not document or not document['public_uuid']:
                    raise InvalidDocumentError('Documento não encontrado na organização.')
                if document['updated_at'] != expected_version:
                    raise InvalidDocumentError('A versão do documento mudou.')
                if any(key not in document.keys() or document[key] != value
                       for key,value in previous_state.items()):
                    raise InvalidDocumentError('O estado anterior não corresponde ao documento atual.')
                if conn.execute('''SELECT 1 FROM sync_jobs WHERE document_id=?
                    AND status IN ('PENDING','RUNNING','RETRY','UNCERTAIN','ERROR','HELD') LIMIT 1''',
                    (document_id,)).fetchone():
                    raise InvalidDocumentError('Já existe um trabalho pendente para este documento.')
                if conn.execute('''SELECT 1 FROM document_cloud_links WHERE organization_id=?
                    AND document_id=? AND (document_uuid!=? OR status!='VERIFIED') LIMIT 1''',
                    (organization_id,document_id,document['public_uuid'])).fetchone():
                    raise InvalidDocumentError('Existem réplicas que precisam de verificação.')
                links = conn.execute('''SELECT l.* FROM document_cloud_links l JOIN cloud_accounts a
                    ON a.id=l.cloud_account_id AND a.organization_id=l.organization_id AND a.provider=l.provider
                    WHERE l.organization_id=? AND l.document_id=? AND l.document_uuid=? AND l.status='VERIFIED'
                    ORDER BY l.id''', (organization_id, document_id, document['public_uuid'])).fetchall()
                if not links:
                    raise InvalidDocumentError('O documento não possui réplicas verificadas.')
                cursor = conn.execute('''INSERT INTO document_sync_events(event_uuid,organization_id,document_id,
                    document_uuid,actor_json,operation,previous_state_json,requested_change_json,expected_version,status,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,'PENDING',?)''',
                    (event_uuid, organization_id, document_id, document['public_uuid'],
                     self.audit.serialize_actor(actor), operation, json.dumps(previous_state, ensure_ascii=False),
                     json.dumps(requested_change, ensure_ascii=False), expected_version, now))
                for link in links:
                    job = self.queue.enqueue(document_id, operation, link['provider'], actor=actor,
                        organization_id=organization_id, cloud_account_id=link['cloud_account_id'],
                        mount_id=link['mount_id'], remote_id=link['remote_id'], held=True)
                    conn.execute('INSERT INTO document_sync_event_jobs(event_id,job_id) VALUES(?,?)',
                                 (cursor.lastrowid, job.id))
                self.audit.record('DOCUMENT_SYNC_EVENT_CREATED', organization_id=organization_id,
                    actor=actor, target_type='document', target_id=document_id,
                    details={'event_uuid': event_uuid, 'operation': operation,
                             'document_uuid': document['public_uuid'], 'replicas': len(links)})
        except sqlite3.IntegrityError as exc:
            raise InvalidDocumentError('Já existe uma operação incompatível para este documento.') from exc
        return event_uuid
