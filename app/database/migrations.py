from __future__ import annotations

import logging
import hashlib
import json
import ntpath
import sqlite3
from pathlib import Path
from uuid import uuid4

from app.errors.persistence_exceptions import DatabaseError

logger = logging.getLogger(__name__)
CURRENT_SCHEMA_VERSION = 38
GIB = 1024 ** 3


def _has_user_tables(connection: sqlite3.Connection) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' LIMIT 1"
    ).fetchone() is not None


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}


def _create_legacy_tables(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            original_name TEXT, path TEXT NOT NULL, file_type TEXT,
            extension TEXT, size INTEGER, category TEXT, tags TEXT,
            favorite INTEGER DEFAULT 0, checksum TEXT, created_at TEXT,
            updated_at TEXT, last_accessed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, document_id INTEGER,
            action TEXT NOT NULL, description TEXT, created_at TEXT NOT NULL
        );
        """
    )


def _upgrade_documents(connection: sqlite3.Connection) -> None:
    columns = _columns(connection, "documents")
    additions = {
        "description": "TEXT",
        "status": "TEXT NOT NULL DEFAULT 'ACTIVE'",
        "source_path": "TEXT",
        "storage_path": "TEXT",
        "internal_name": "TEXT",
        "managed": "INTEGER NOT NULL DEFAULT 0",
        "organization_id": "INTEGER",
        "folder_id": "INTEGER",
        "cloud_status": "TEXT NOT NULL DEFAULT 'LOCAL_ONLY'",
        "cloud_provider": "TEXT",
        "remote_id": "TEXT",
        "remote_version": "TEXT",
        "last_synced_at": "TEXT",
    }
    for name, declaration in additions.items():
        if name not in columns:
            connection.execute(f"ALTER TABLE documents ADD COLUMN {name} {declaration}")
    connection.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_documents_name ON documents(name);
        CREATE INDEX IF NOT EXISTS idx_documents_file_type ON documents(file_type);
        CREATE INDEX IF NOT EXISTS idx_documents_checksum ON documents(checksum);
        CREATE INDEX IF NOT EXISTS idx_documents_favorite ON documents(favorite);
        CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
        CREATE INDEX IF NOT EXISTS idx_documents_created_at ON documents(created_at);
        CREATE INDEX IF NOT EXISTS idx_documents_storage_path ON documents(storage_path);
        CREATE INDEX IF NOT EXISTS idx_documents_organization ON documents(organization_id);
        CREATE INDEX IF NOT EXISTS idx_documents_folder ON documents(folder_id);
        CREATE INDEX IF NOT EXISTS idx_documents_org_checksum ON documents(organization_id, checksum);
        CREATE INDEX IF NOT EXISTS idx_documents_cloud_status ON documents(cloud_status);
        CREATE INDEX IF NOT EXISTS idx_history_document ON history(document_id);
        """
    )


def _upgrade_organizations(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS organizations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            slug TEXT NOT NULL UNIQUE,
            icon TEXT,
            color TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'DELETED'))
        );
        CREATE TABLE IF NOT EXISTS folders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            parent_id INTEGER,
            name TEXT NOT NULL,
            description TEXT,
            icon TEXT,
            color TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'DELETED')),
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (parent_id) REFERENCES folders(id),
            UNIQUE (organization_id, parent_id, name)
        );
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_organizations_status ON organizations(status);
        CREATE INDEX IF NOT EXISTS idx_folders_organization ON folders(organization_id);
        CREATE INDEX IF NOT EXISTS idx_folders_parent ON folders(parent_id);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_folders_sibling_name
            ON folders(organization_id, COALESCE(parent_id, 0), lower(name))
            WHERE status = 'ACTIVE';
        """
    )
    now = connection.execute("SELECT datetime('now')").fetchone()[0]
    connection.execute(
        """
        INSERT INTO organizations (
            name, description, slug, icon, color, created_at, updated_at, is_default, status
        ) SELECT ?, ?, ?, ?, ?, ?, ?, 1, 'ACTIVE'
        WHERE NOT EXISTS (SELECT 1 FROM organizations)
        """,
        ("Minha Organização", "Organização padrão do SmartFile", "minha-organizacao", "organization", "#2563eb", now, now),
    )
    default_id = connection.execute(
        "SELECT id FROM organizations WHERE status = 'ACTIVE' ORDER BY is_default DESC, id LIMIT 1"
    ).fetchone()[0]
    connection.execute(
        "UPDATE documents SET organization_id = ? WHERE organization_id IS NULL",
        (default_id,),
    )
    connection.execute(
        "INSERT OR IGNORE INTO app_settings (key, value) VALUES ('active_organization_id', ?)",
        (str(default_id),),
    )


def _upgrade_cloud(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS cloud_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            provider TEXT NOT NULL CHECK (provider IN ('ONEDRIVE', 'GOOGLE_DRIVE')),
            email TEXT,
            display_name TEXT,
            access_token TEXT NOT NULL,
            refresh_token TEXT,
            expires_at TEXT,
            status TEXT NOT NULL DEFAULT 'ACTIVE',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS cloud_settings (
            organization_id INTEGER PRIMARY KEY,
            cloud_account_id INTEGER,
            sync_mode TEXT NOT NULL DEFAULT 'LOCAL',
            remote_root_id TEXT,
            last_sync TEXT,
            delta_token TEXT,
            paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)),
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (cloud_account_id) REFERENCES cloud_accounts(id)
        );
        CREATE TABLE IF NOT EXISTS sync_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            operation TEXT NOT NULL,
            provider TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            attempts INTEGER NOT NULL DEFAULT 0,
            last_error TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents(id)
        );
        CREATE INDEX IF NOT EXISTS idx_sync_jobs_status ON sync_jobs(status, created_at);
        CREATE INDEX IF NOT EXISTS idx_sync_jobs_document ON sync_jobs(document_id);
        CREATE INDEX IF NOT EXISTS idx_cloud_accounts_provider ON cloud_accounts(provider, status);
        """
    )
    connection.execute(
        """
        INSERT OR IGNORE INTO cloud_settings (organization_id, sync_mode, paused)
        SELECT id, 'LOCAL', 0 FROM organizations
        """
    )
    if "token_ref" not in _columns(connection, "cloud_accounts"):
        connection.execute("ALTER TABLE cloud_accounts ADD COLUMN token_ref TEXT")


def _upgrade_cloud_organization_structure(connection: sqlite3.Connection) -> None:
    """Persiste o vínculo entre pastas lógicas e diretórios dos providers."""

    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS cloud_folder_mappings (
            organization_id INTEGER NOT NULL,
            folder_id INTEGER NOT NULL,
            provider TEXT NOT NULL CHECK (provider IN ('ONEDRIVE', 'GOOGLE_DRIVE')),
            remote_id TEXT NOT NULL,
            remote_parent_id TEXT,
            remote_name TEXT NOT NULL,
            synced_at TEXT NOT NULL,
            PRIMARY KEY (organization_id, folder_id, provider),
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (folder_id) REFERENCES folders(id)
        );
        CREATE INDEX IF NOT EXISTS idx_cloud_folder_remote
            ON cloud_folder_mappings(organization_id, provider, remote_id);
        """
    )


def _upgrade_cloud_folder_adoption(connection: sqlite3.Connection) -> None:
    """Distingue árvores gerenciadas de pastas remotas adotadas."""

    columns = _columns(connection, "cloud_folder_mappings")
    if "cloud_account_id" not in columns:
        connection.execute(
            "ALTER TABLE cloud_folder_mappings ADD COLUMN "
            "cloud_account_id INTEGER REFERENCES cloud_accounts(id)"
        )
    if "management_mode" not in columns:
        connection.execute(
            "ALTER TABLE cloud_folder_mappings ADD COLUMN management_mode TEXT "
            "NOT NULL DEFAULT 'MANAGED' "
            "CHECK (management_mode IN ('MANAGED','ADOPTED'))"
        )
    connection.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_cloud_folder_account
            ON cloud_folder_mappings(organization_id, cloud_account_id, provider);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_cloud_folder_account_remote
            ON cloud_folder_mappings(
                organization_id, cloud_account_id, provider, remote_id
            ) WHERE cloud_account_id IS NOT NULL;
        """
    )


def _upgrade_auth(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            email TEXT UNIQUE COLLATE NOCASE,
            display_name TEXT NOT NULL,
            phone TEXT,
            password_hash TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            is_superuser INTEGER NOT NULL DEFAULT 0 CHECK (is_superuser IN (0, 1)),
            failed_login_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TEXT,
            last_login_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token_hash TEXT,
            created_at TEXT NOT NULL,
            expires_at TEXT,
            last_activity_at TEXT,
            revoked_at TEXT,
            device_name TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS organization_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('OWNER', 'ADMIN', 'EDITOR', 'VIEWER')),
            status TEXT NOT NULL DEFAULT 'ACTIVE',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            UNIQUE (organization_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, revoked_at);
        CREATE INDEX IF NOT EXISTS idx_members_user ON organization_members(user_id, status);
        CREATE INDEX IF NOT EXISTS idx_members_organization ON organization_members(organization_id, status);
        """
    )


def _upgrade_administration(connection: sqlite3.Connection) -> None:
    organization_columns = _columns(connection, "organizations")
    if "archived_at" not in organization_columns:
        connection.execute("ALTER TABLE organizations ADD COLUMN archived_at TEXT")

    user_additions = {
        "avatar_path": "TEXT",
        "avatar_initials": "TEXT",
        "avatar_color": "TEXT",
        "must_change_password": "INTEGER NOT NULL DEFAULT 0",
    }
    user_columns = _columns(connection, "users")
    for name, declaration in user_additions.items():
        if name not in user_columns:
            connection.execute(f"ALTER TABLE users ADD COLUMN {name} {declaration}")

    member_additions = {
        "invited_by_user_id": "INTEGER",
        "joined_at": "TEXT",
        "deactivated_at": "TEXT",
    }
    member_columns = _columns(connection, "organization_members")
    for name, declaration in member_additions.items():
        if name not in member_columns:
            connection.execute(f"ALTER TABLE organization_members ADD COLUMN {name} {declaration}")
    connection.execute(
        "UPDATE organization_members SET joined_at=created_at WHERE joined_at IS NULL"
    )
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            organization_id INTEGER,
            action TEXT NOT NULL,
            target_type TEXT,
            target_id INTEGER,
            description TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (organization_id) REFERENCES organizations(id)
        );
        CREATE INDEX IF NOT EXISTS idx_audit_organization
            ON audit_log(organization_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_audit_user
            ON audit_log(user_id, created_at DESC);
        """
    )


def _upgrade_system_administrator(connection: sqlite3.Connection) -> None:
    """Garante um administrador global sem ampliar privilégios de ADMIN organizacional."""
    connection.execute(
        """UPDATE users SET is_superuser=1, updated_at=COALESCE(updated_at, datetime('now'))
           WHERE id=(SELECT id FROM users WHERE is_active=1 ORDER BY id LIMIT 1)
             AND NOT EXISTS (SELECT 1 FROM users WHERE is_superuser=1 AND is_active=1)"""
    )


def _upgrade_password_recovery(connection: sqlite3.Connection) -> None:
    """Adiciona códigos de recuperação de uso único sem persistir o segredo."""
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS password_recovery_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            code_lookup TEXT NOT NULL,
            code_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_password_recovery_user
            ON password_recovery_codes(user_id, used_at, expires_at);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_password_recovery_lookup
            ON password_recovery_codes(user_id, code_lookup);
        """
    )


def _upgrade_storage_quotas(connection: sqlite3.Connection) -> None:
    """Adiciona cotas lógicas em GB e migra o uso dos arquivos gerenciados."""
    organization_columns = _columns(connection, "organizations")
    for name, declaration in {
        "template_code": "TEXT NOT NULL DEFAULT 'EMPTY'",
        "storage_plan_code": "TEXT NOT NULL DEFAULT 'PERSONAL_10GB'",
    }.items():
        if name not in organization_columns:
            connection.execute(f"ALTER TABLE organizations ADD COLUMN {name} {declaration}")

    document_columns = _columns(connection, "documents")
    for name, declaration in {
        "source_type": "TEXT NOT NULL DEFAULT 'IMPORT'",
        "tags": "TEXT",
        "document_date": "TEXT",
        "notes": "TEXT",
    }.items():
        if name not in document_columns:
            connection.execute(f"ALTER TABLE documents ADD COLUMN {name} {declaration}")

    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS storage_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            quota_bytes INTEGER NOT NULL CHECK (quota_bytes >= 0),
            description TEXT,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS organization_storage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL UNIQUE,
            storage_plan_id INTEGER NOT NULL,
            quota_bytes INTEGER NOT NULL CHECK (quota_bytes >= 0),
            used_bytes INTEGER NOT NULL DEFAULT 0 CHECK (used_bytes >= 0),
            reserved_bytes INTEGER NOT NULL DEFAULT 0 CHECK (reserved_bytes >= 0),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (storage_plan_id) REFERENCES storage_plans(id)
        );
        CREATE TABLE IF NOT EXISTS storage_reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            operation_id TEXT NOT NULL UNIQUE,
            organization_id INTEGER NOT NULL,
            size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
            status TEXT NOT NULL CHECK (status IN ('RESERVED', 'COMMITTED', 'RELEASED', 'EXPIRED')),
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            committed_at TEXT,
            released_at TEXT,
            FOREIGN KEY (organization_id) REFERENCES organizations(id)
        );
        CREATE INDEX IF NOT EXISTS idx_storage_reservations_status
            ON storage_reservations(status, expires_at);
        CREATE INDEX IF NOT EXISTS idx_storage_reservations_organization
            ON storage_reservations(organization_id, status);
        CREATE INDEX IF NOT EXISTS idx_documents_source_type ON documents(source_type);
        """
    )
    now = connection.execute("SELECT datetime('now')").fetchone()[0]
    plans = (
        ("PERSONAL_10GB", "Pessoal 10 GB", 10 * GIB, "Cota lógica pessoal de 10 GB"),
        ("STUDENT_20GB", "Estudante 20 GB", 20 * GIB, "Cota lógica estudantil de 20 GB"),
        ("BUSINESS_60GB", "Empresarial 60 GB", 60 * GIB, "Cota lógica empresarial de 60 GB"),
    )
    connection.executemany(
        """
        INSERT INTO storage_plans (code, name, quota_bytes, description, is_active, created_at, updated_at)
        VALUES (?, ?, ?, ?, 1, ?, ?)
        ON CONFLICT(code) DO UPDATE SET name=excluded.name, quota_bytes=excluded.quota_bytes,
            description=excluded.description, is_active=1, updated_at=excluded.updated_at
        """,
        ((*plan, now, now) for plan in plans),
    )
    connection.execute(
        """
        INSERT OR IGNORE INTO organization_storage (
            organization_id, storage_plan_id, quota_bytes, used_bytes, reserved_bytes, created_at, updated_at
        )
        SELECT o.id, p.id, p.quota_bytes,
            COALESCE((SELECT SUM(d.size) FROM documents d
                      WHERE d.organization_id=o.id AND d.managed=1), 0),
            0, ?, ?
        FROM organizations o
        JOIN storage_plans p ON p.code = COALESCE(NULLIF(o.storage_plan_code, ''), 'PERSONAL_10GB')
        """,
        (now, now),
    )


def _upgrade_profile_resources(connection: sqlite3.Connection) -> None:
    """Separa perfil de recursos do template e cria fundações empresariais."""
    if "profile_code" not in _columns(connection, "organizations"):
        connection.execute(
            "ALTER TABLE organizations ADD COLUMN profile_code TEXT NOT NULL DEFAULT 'EMPTY'"
        )
        connection.execute(
            "UPDATE organizations SET profile_code=COALESCE(NULLIF(template_code,''),'EMPTY')"
        )
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS organization_transport_settings (
            organization_id INTEGER PRIMARY KEY,
            mode TEXT NOT NULL DEFAULT 'LOCAL'
                CHECK (mode IN ('LOCAL','NAS','HTTPS','LAN')),
            endpoint TEXT,
            enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0,1)),
            verify_tls INTEGER NOT NULL DEFAULT 1 CHECK (verify_tls IN (0,1)),
            updated_by_user_id INTEGER,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS document_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            requested_by_user_id INTEGER,
            assigned_to_user_id INTEGER,
            status TEXT NOT NULL DEFAULT 'OPEN'
                CHECK (status IN ('OPEN','IN_PROGRESS','COMPLETED','CANCELLED','OVERDUE')),
            due_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            completed_at TEXT,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (requested_by_user_id) REFERENCES users(id),
            FOREIGN KEY (assigned_to_user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_document_requests_org_status_due
            ON document_requests(organization_id, status, due_at);
        CREATE INDEX IF NOT EXISTS idx_documents_smart_search
            ON documents(organization_id, status, file_type, source_type, created_at);
        CREATE INDEX IF NOT EXISTS idx_documents_org_category
            ON documents(organization_id, category COLLATE NOCASE);
        CREATE INDEX IF NOT EXISTS idx_documents_org_favorite
            ON documents(organization_id, favorite, status);
        """
    )


def _upgrade_business_feature_policy(connection: sqlite3.Connection) -> None:
    """Persiste recursos opcionais e prepara referência segura de credencial."""
    connection.execute(
        """
        UPDATE organizations SET profile_code='EMPTY'
        WHERE profile_code IS NULL
           OR profile_code NOT IN ('PERSONAL','STUDENT','BUSINESS','EMPTY')
        """
    )
    if "credential_ref" not in _columns(connection, "organization_transport_settings"):
        connection.execute(
            "ALTER TABLE organization_transport_settings ADD COLUMN credential_ref TEXT"
        )
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS organization_feature_settings (
            organization_id INTEGER NOT NULL,
            feature_code TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0,1)),
            updated_by_user_id INTEGER,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (organization_id, feature_code),
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_organization_features_enabled
            ON organization_feature_settings(organization_id, enabled, feature_code);
        """
    )
    profile_features = {
        "PERSONAL": (
            "contextual_actions", "smart_search", "indexed_filters", "cloud_sync",
            "cloud_protection", "audit_history",
        ),
        "STUDENT": (
            "contextual_actions", "smart_search", "indexed_filters", "cloud_sync",
            "cloud_protection", "digital_signature", "audit_history",
        ),
        "BUSINESS": (
            "contextual_actions", "smart_search", "indexed_filters", "cloud_sync",
            "cloud_protection", "digital_signature", "access_control", "server_transport",
            "document_requests", "deadline_timers", "audit_history",
        ),
        "EMPTY": ("contextual_actions", "smart_search", "indexed_filters", "audit_history"),
    }
    business_defaults = {
        "contextual_actions", "smart_search", "indexed_filters", "cloud_protection",
        "digital_signature", "access_control", "audit_history",
    }
    now = connection.execute("SELECT datetime('now')").fetchone()[0]
    for organization_id, profile_code in connection.execute(
        "SELECT id, profile_code FROM organizations"
    ).fetchall():
        features = profile_features.get(profile_code, profile_features["EMPTY"])
        enabled = set(features) if profile_code != "BUSINESS" else set(business_defaults)
        if profile_code == "BUSINESS":
            if connection.execute(
                "SELECT 1 FROM organization_transport_settings WHERE organization_id=? AND enabled=1",
                (organization_id,),
            ).fetchone():
                enabled.add("server_transport")
            if connection.execute(
                "SELECT 1 FROM document_requests WHERE organization_id=? LIMIT 1",
                (organization_id,),
            ).fetchone():
                enabled.add("document_requests")
            if connection.execute(
                "SELECT 1 FROM document_requests WHERE organization_id=? AND due_at IS NOT NULL LIMIT 1",
                (organization_id,),
            ).fetchone():
                enabled.add("deadline_timers")
            if connection.execute(
                """
                SELECT 1 FROM cloud_settings WHERE organization_id=?
                AND (sync_mode!='LOCAL' OR cloud_account_id IS NOT NULL)
                """,
                (organization_id,),
            ).fetchone():
                enabled.add("cloud_sync")
        connection.executemany(
            """
            INSERT OR IGNORE INTO organization_feature_settings (
                organization_id, feature_code, enabled, updated_by_user_id, updated_at
            ) VALUES (?, ?, ?, NULL, ?)
            """,
            [
                (organization_id, feature_code, int(feature_code in enabled), now)
                for feature_code in features
            ],
        )


def _upgrade_corporate_transport_jobs(connection: sqlite3.Connection) -> None:
    """Cria a fila NAS sem compartilhar estado ou chaves com a Cloud Layer."""
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS transport_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            document_id INTEGER NOT NULL,
            operation TEXT NOT NULL CHECK (operation IN ('UPLOAD','DELETE')),
            transport_mode TEXT NOT NULL CHECK (transport_mode IN ('NAS','HTTPS','LAN')),
            status TEXT NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING','RUNNING','RETRY','COMPLETED','FAILED','CANCELLED')),
            attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            last_error TEXT,
            remote_path TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            completed_at TEXT,
            FOREIGN KEY (organization_id) REFERENCES organizations(id)
        );
        CREATE INDEX IF NOT EXISTS idx_transport_jobs_status
            ON transport_jobs(status, attempts, created_at, id);
        CREATE INDEX IF NOT EXISTS idx_transport_jobs_organization
            ON transport_jobs(organization_id, status, created_at);
        CREATE INDEX IF NOT EXISTS idx_transport_jobs_document
            ON transport_jobs(document_id, operation, status);
        CREATE INDEX IF NOT EXISTS idx_transport_jobs_created
            ON transport_jobs(created_at, id);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_transport_jobs_active_operation
            ON transport_jobs(organization_id, document_id, operation)
            WHERE status IN ('PENDING','RUNNING','RETRY');
        """
    )


def _upgrade_transport_targets(connection: sqlite3.Connection) -> None:
    """Vincula jobs ao snapshot físico sem presumir destinos históricos."""
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS organization_transport_targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            mode TEXT NOT NULL CHECK (mode IN ('NAS','HTTPS','LAN')),
            endpoint TEXT NOT NULL,
            credential_ref TEXT,
            verify_tls INTEGER NOT NULL DEFAULT 1 CHECK (verify_tls IN (0,1)),
            fingerprint TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'ACTIVE'
                CHECK (status IN ('ACTIVE','RETIRED')),
            created_by_user_id INTEGER,
            created_at TEXT NOT NULL,
            retired_at TEXT,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (created_by_user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_transport_targets_organization
            ON organization_transport_targets(organization_id, status, created_at);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_transport_targets_one_active
            ON organization_transport_targets(organization_id) WHERE status='ACTIVE';
        """
    )
    if "current_target_id" not in _columns(
        connection, "organization_transport_settings"
    ):
        connection.execute(
            "ALTER TABLE organization_transport_settings "
            "ADD COLUMN current_target_id INTEGER "
            "REFERENCES organization_transport_targets(id)"
        )
    if "transport_target_id" not in _columns(connection, "transport_jobs"):
        connection.execute(
            "ALTER TABLE transport_jobs ADD COLUMN transport_target_id INTEGER "
            "REFERENCES organization_transport_targets(id)"
        )
    if "reconciliation_status" not in _columns(connection, "transport_jobs"):
        connection.execute(
            "ALTER TABLE transport_jobs ADD COLUMN reconciliation_status TEXT "
            "NOT NULL DEFAULT 'NEEDS_RECONCILIATION' "
            "CHECK (reconciliation_status IN ('RESOLVED','NEEDS_RECONCILIATION'))"
        )

    now = connection.execute("SELECT datetime('now')").fetchone()[0]
    settings_rows = connection.execute(
        """
        SELECT s.*, o.slug FROM organization_transport_settings s
        JOIN organizations o ON o.id=s.organization_id
        WHERE s.mode IN ('NAS','HTTPS','LAN') AND s.endpoint IS NOT NULL
        """
    ).fetchall()
    current_targets: dict[int, tuple[int, str, str]] = {}
    for row in settings_rows:
        organization_id = int(row["organization_id"])
        existing = connection.execute(
            """
            SELECT id, endpoint FROM organization_transport_targets
            WHERE organization_id=? AND status='ACTIVE'
            ORDER BY id DESC LIMIT 1
            """,
            (organization_id,),
        ).fetchone()
        created = existing is None
        if created:
            fingerprint = _transport_target_fingerprint(
                organization_id, row["mode"], row["endpoint"],
                bool(row["verify_tls"]), row["credential_ref"],
            )
            cursor = connection.execute(
                """
                INSERT INTO organization_transport_targets (
                    organization_id, mode, endpoint, credential_ref, verify_tls,
                    fingerprint, status, created_by_user_id, created_at, retired_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, NULL)
                """,
                (
                    organization_id, row["mode"], row["endpoint"],
                    row["credential_ref"], int(row["verify_tls"]), fingerprint,
                    row["updated_by_user_id"], now,
                ),
            )
            target_id = int(cursor.lastrowid)
            target_endpoint = str(row["endpoint"])
        else:
            target_id = int(existing["id"])
            target_endpoint = str(existing["endpoint"])
        connection.execute(
            "UPDATE organization_transport_settings SET current_target_id=? "
            "WHERE organization_id=?",
            (target_id, organization_id),
        )
        current_targets[organization_id] = (
            target_id, target_endpoint, str(row["slug"]),
        )
        if created:
            connection.executemany(
                """
                INSERT INTO audit_log (
                    user_id, organization_id, action, target_type, target_id,
                    description, created_at
                ) VALUES (?, ?, ?, 'transport_target', ?, ?, ?)
                """,
                [
                    (
                        row["updated_by_user_id"], organization_id,
                        "TRANSPORT_TARGET_CREATED", target_id,
                        "Destino de transporte atual preservado durante a migração.", now,
                    ),
                    (
                        row["updated_by_user_id"], organization_id,
                        "TRANSPORT_TARGET_ACTIVATED", target_id,
                        "Destino de transporte ativado durante a migração.", now,
                    ),
                ],
            )

    jobs = connection.execute(
        "SELECT id, organization_id, remote_path FROM transport_jobs"
    ).fetchall()
    for job in jobs:
        target = current_targets.get(int(job["organization_id"]))
        if target and job["remote_path"] and _legacy_remote_matches_target(
            str(job["remote_path"]), target[1], target[2], int(job["organization_id"])
        ):
            connection.execute(
                """
                UPDATE transport_jobs SET transport_target_id=?,
                    reconciliation_status='RESOLVED' WHERE id=?
                """,
                (target[0], job["id"]),
            )
            continue
        connection.execute(
            """
            UPDATE transport_jobs SET transport_target_id=NULL,
                reconciliation_status='NEEDS_RECONCILIATION' WHERE id=?
            """,
            (job["id"],),
        )
        if job["id"] and job["organization_id"]:
            connection.execute(
                """
                INSERT INTO audit_log (
                    user_id, organization_id, action, target_type, target_id,
                    description, created_at
                ) VALUES (NULL, ?, 'TRANSPORT_RECONCILIATION_REQUIRED',
                          'transport_job', ?, ?, ?)
                """,
                (
                    job["organization_id"], job["id"],
                    "A identidade do destino do job legado não pôde ser comprovada.",
                    now,
                ),
            )
    connection.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_transport_jobs_target
            ON transport_jobs(transport_target_id, status, created_at);
        CREATE INDEX IF NOT EXISTS idx_transport_jobs_reconciliation
            ON transport_jobs(organization_id, reconciliation_status, status);
        """
    )


def _transport_target_fingerprint(
    organization_id: int, mode: str, endpoint: str,
    verify_tls: bool, credential_ref: str | None,
) -> str:
    material = "\0".join((
        str(organization_id), str(mode).upper(), str(endpoint),
        "1" if verify_tls else "0", credential_ref or "",
    ))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _legacy_remote_matches_target(
    remote_path: str, endpoint: str, slug: str, organization_id: int,
) -> bool:
    segment = f"{slug}-{organization_id}"
    if endpoint.startswith("\\\\"):
        root = ntpath.normcase(ntpath.normpath(
            ntpath.join(endpoint, "SmartFile", segment, "Documents")
        ))
        candidate = ntpath.normcase(ntpath.normpath(remote_path))
        try:
            return ntpath.commonpath((root, candidate)) == root and candidate != root
        except ValueError:
            return False
    try:
        root = (
            Path(endpoint).expanduser() / "SmartFile" / segment / "Documents"
        ).resolve(strict=False)
        candidate = Path(remote_path).expanduser().resolve(strict=False)
        return candidate != root and candidate.is_relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return False


def _upgrade_document_delivery(connection: sqlite3.Connection) -> None:
    """Evolui solicitações e cria a entrega documental 1:1 (schema 18)."""
    columns = _columns(connection, "document_requests")
    if "started_at" not in columns:
        connection.execute("ALTER TABLE document_requests RENAME TO document_requests_v17")
        connection.executescript(
            """
            CREATE TABLE document_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_uuid TEXT NOT NULL UNIQUE,
                organization_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                requested_by_user_id INTEGER,
                assigned_to_user_id INTEGER,
                status TEXT NOT NULL DEFAULT 'OPEN'
                    CHECK (status IN ('OPEN','IN_PROGRESS','ATTENDED','DELIVERING','DELIVERED','COMPLETED','CANCELLED')),
                due_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                started_at TEXT,
                attended_at TEXT,
                delivered_at TEXT,
                completed_at TEXT,
                cancelled_at TEXT,
                origin_instance_id TEXT,
                target_instance_id TEXT,
                FOREIGN KEY (organization_id) REFERENCES organizations(id),
                FOREIGN KEY (requested_by_user_id) REFERENCES users(id),
                FOREIGN KEY (assigned_to_user_id) REFERENCES users(id)
            );
            INSERT INTO document_requests (
                id, request_uuid, organization_id, title, description, requested_by_user_id,
                assigned_to_user_id, status, due_at, created_at, updated_at,
                completed_at, cancelled_at, origin_instance_id, target_instance_id
            )
            SELECT id, 'legacy-' || id, organization_id, title, description, requested_by_user_id,
                   assigned_to_user_id,
                   CASE status WHEN 'OVERDUE' THEN 'OPEN' ELSE status END,
                   due_at, created_at, updated_at, completed_at,
                   CASE WHEN status='CANCELLED' THEN updated_at END, NULL, NULL
            FROM document_requests_v17;
            DROP TABLE document_requests_v17;
            """
        )
        for row in connection.execute(
            "SELECT id FROM document_requests WHERE request_uuid LIKE 'legacy-%'"
        ).fetchall():
            connection.execute(
                "UPDATE document_requests SET request_uuid=? WHERE id=?",
                (str(uuid4()), row[0]),
            )
    connection.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_document_requests_org_status_due
            ON document_requests(organization_id, status, due_at);
        CREATE TABLE IF NOT EXISTS smartfile_instances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            instance_id TEXT NOT NULL UNIQUE,
            organization_id INTEGER NOT NULL,
            device_name TEXT NOT NULL,
            owner_user_id INTEGER,
            current_ip TEXT NOT NULL,
            http_port INTEGER NOT NULL CHECK (http_port BETWEEN 1024 AND 65535),
            enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
            is_local INTEGER NOT NULL DEFAULT 0 CHECK (is_local IN (0,1)),
            created_at TEXT NOT NULL,
            last_seen_at TEXT,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (owner_user_id) REFERENCES users(id)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_instance_local_org
            ON smartfile_instances(organization_id) WHERE is_local=1;
        CREATE TABLE IF NOT EXISTS document_request_documents (
            request_id INTEGER NOT NULL,
            document_id INTEGER NOT NULL,
            linked_by_user_id INTEGER,
            created_at TEXT NOT NULL,
            PRIMARY KEY (request_id, document_id),
            FOREIGN KEY (request_id) REFERENCES document_requests(id) ON DELETE CASCADE,
            FOREIGN KEY (document_id) REFERENCES documents(id),
            FOREIGN KEY (linked_by_user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS document_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            delivery_uuid TEXT NOT NULL UNIQUE,
            protocol_number TEXT NOT NULL UNIQUE,
            organization_id INTEGER NOT NULL,
            request_id INTEGER,
            sender_user_id INTEGER,
            recipient_user_id INTEGER,
            sender_instance_id TEXT NOT NULL,
            recipient_instance_id TEXT NOT NULL,
            recipient_host TEXT NOT NULL,
            recipient_port INTEGER NOT NULL,
            direction TEXT NOT NULL CHECK (direction IN ('OUTGOING','INCOMING')),
            message TEXT,
            status TEXT NOT NULL CHECK (status IN ('CREATED','QUEUED','SENDING','DELIVERED','VIEWED','ACKNOWLEDGED','FAILED','CANCELLED')),
            attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt_at TEXT,
            last_error TEXT,
            created_at TEXT NOT NULL,
            queued_at TEXT,
            sent_at TEXT,
            delivered_at TEXT,
            viewed_at TEXT,
            viewed_by_user_id INTEGER,
            acknowledged_at TEXT,
            completed_at TEXT,
            cancelled_at TEXT,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (request_id) REFERENCES document_requests(id),
            FOREIGN KEY (sender_user_id) REFERENCES users(id),
            FOREIGN KEY (recipient_user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS document_delivery_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_uuid TEXT NOT NULL UNIQUE,
            delivery_id INTEGER NOT NULL,
            document_id INTEGER,
            logical_name TEXT NOT NULL,
            size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            transfer_status TEXT NOT NULL DEFAULT 'PENDING'
                CHECK (transfer_status IN ('PENDING','SENDING','RECEIVED','VERIFIED','FAILED')),
            received_path TEXT,
            sent_at TEXT,
            received_at TEXT,
            FOREIGN KEY (delivery_id) REFERENCES document_deliveries(id) ON DELETE CASCADE,
            FOREIGN KEY (document_id) REFERENCES documents(id)
        );
        CREATE TABLE IF NOT EXISTS delivery_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            request_id INTEGER,
            delivery_id INTEGER,
            event_type TEXT NOT NULL,
            actor_user_id INTEGER,
            description TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (request_id) REFERENCES document_requests(id),
            FOREIGN KEY (delivery_id) REFERENCES document_deliveries(id) ON DELETE CASCADE,
            FOREIGN KEY (actor_user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_delivery_org_direction_status
            ON document_deliveries(organization_id, direction, status);
        CREATE INDEX IF NOT EXISTS idx_delivery_retry
            ON document_deliveries(status, next_attempt_at);
        CREATE INDEX IF NOT EXISTS idx_delivery_items_delivery
            ON document_delivery_items(delivery_id);
        CREATE INDEX IF NOT EXISTS idx_delivery_history_request
            ON delivery_history(request_id, created_at);
        """
    )


def _upgrade_delivery_acknowledgement_receipts(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS delivery_acknowledgement_receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            receipt_uuid TEXT NOT NULL UNIQUE,
            delivery_id INTEGER NOT NULL UNIQUE,
            organization_id INTEGER NOT NULL,
            signer_user_id INTEGER,
            signer_username TEXT NOT NULL,
            signature_method TEXT NOT NULL
                CHECK (signature_method IN ('DRAWN','IMPORTED_IMAGE')),
            direction TEXT NOT NULL CHECK (direction IN ('LOCAL','REMOTE')),
            pdf_path TEXT,
            size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            status TEXT NOT NULL CHECK
                (status IN ('CREATED','QUEUED','SENDING','RECEIVING','VERIFIED','FAILED')),
            attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt_at TEXT,
            last_error TEXT,
            created_at TEXT NOT NULL,
            sent_at TEXT,
            received_at TEXT,
            FOREIGN KEY (delivery_id) REFERENCES document_deliveries(id) ON DELETE CASCADE,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (signer_user_id) REFERENCES users(id)
        );
        CREATE INDEX IF NOT EXISTS idx_delivery_receipt_retry
            ON delivery_acknowledgement_receipts(status, next_attempt_at);
        CREATE INDEX IF NOT EXISTS idx_delivery_receipt_org
            ON delivery_acknowledgement_receipts(organization_id, created_at);
        """
    )


def _rows_as_dicts(connection: sqlite3.Connection, query: str) -> list[dict]:
    cursor = connection.execute(query)
    columns = [item[0] for item in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _upgrade_integrity_and_cloud_ownership_v21(
    connection: sqlite3.Connection,
) -> None:
    """Preserva evidências documentais e torna a organização dona da conta Cloud."""

    connection.execute("PRAGMA defer_foreign_keys = ON")
    connection.executescript(
        """
        ALTER TABLE document_request_documents
            RENAME TO document_request_documents_v20;
        CREATE TABLE document_request_documents (
            request_id INTEGER NOT NULL,
            document_id INTEGER NOT NULL,
            linked_by_user_id INTEGER,
            created_at TEXT NOT NULL,
            PRIMARY KEY (request_id, document_id),
            FOREIGN KEY (request_id) REFERENCES document_requests(id) ON DELETE CASCADE,
            FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
            FOREIGN KEY (linked_by_user_id) REFERENCES users(id)
        );
        INSERT INTO document_request_documents
            (request_id,document_id,linked_by_user_id,created_at)
        SELECT request_id,document_id,linked_by_user_id,created_at
        FROM document_request_documents_v20;
        DROP TABLE document_request_documents_v20;

        ALTER TABLE document_delivery_items RENAME TO document_delivery_items_v20;
        CREATE TABLE document_delivery_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_uuid TEXT NOT NULL UNIQUE,
            delivery_id INTEGER NOT NULL,
            document_id INTEGER,
            logical_name TEXT NOT NULL,
            size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            transfer_status TEXT NOT NULL DEFAULT 'PENDING'
                CHECK (transfer_status IN ('PENDING','SENDING','RECEIVED','VERIFIED','FAILED')),
            received_path TEXT,
            sent_at TEXT,
            received_at TEXT,
            FOREIGN KEY (delivery_id) REFERENCES document_deliveries(id) ON DELETE CASCADE,
            FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE SET NULL
        );
        INSERT INTO document_delivery_items (
            id,item_uuid,delivery_id,document_id,logical_name,size,sha256,
            transfer_status,received_path,sent_at,received_at
        ) SELECT id,item_uuid,delivery_id,document_id,logical_name,size,sha256,
                 transfer_status,received_path,sent_at,received_at
          FROM document_delivery_items_v20;
        DROP TABLE document_delivery_items_v20;
        CREATE INDEX idx_delivery_items_delivery
            ON document_delivery_items(delivery_id);

        ALTER TABLE sync_jobs RENAME TO sync_jobs_v20;
        CREATE TABLE sync_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL,
            operation TEXT NOT NULL,
            provider TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            attempts INTEGER NOT NULL DEFAULT 0,
            last_error TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
        );
        INSERT INTO sync_jobs (
            id,document_id,operation,provider,status,attempts,last_error,
            created_at,updated_at
        ) SELECT id,document_id,operation,provider,status,attempts,last_error,
                 created_at,updated_at
          FROM sync_jobs_v20;
        DROP TABLE sync_jobs_v20;
        CREATE INDEX idx_sync_jobs_status ON sync_jobs(status, created_at);
        CREATE INDEX idx_sync_jobs_document ON sync_jobs(document_id);
        """
    )

    accounts = {
        int(row["id"]): row
        for row in _rows_as_dicts(
            connection, "SELECT * FROM cloud_accounts ORDER BY id"
        )
    }
    settings_rows = _rows_as_dicts(
        connection, "SELECT * FROM cloud_settings ORDER BY organization_id"
    )
    mapping_rows = _rows_as_dicts(
        connection,
        "SELECT * FROM cloud_folder_mappings ORDER BY organization_id,folder_id",
    )

    connection.executescript(
        """
        ALTER TABLE cloud_settings RENAME TO cloud_settings_v20;
        ALTER TABLE cloud_folder_mappings RENAME TO cloud_folder_mappings_v20;
        ALTER TABLE cloud_accounts RENAME TO cloud_accounts_v20;

        CREATE TABLE cloud_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            provider TEXT NOT NULL CHECK (provider IN ('ONEDRIVE','GOOGLE_DRIVE')),
            email TEXT,
            display_name TEXT,
            access_token TEXT NOT NULL,
            refresh_token TEXT,
            expires_at TEXT,
            status TEXT NOT NULL DEFAULT 'ACTIVE',
            created_at TEXT NOT NULL,
            token_ref TEXT UNIQUE,
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            UNIQUE (id, organization_id)
        );
        CREATE TABLE cloud_settings (
            organization_id INTEGER PRIMARY KEY,
            cloud_account_id INTEGER,
            sync_mode TEXT NOT NULL DEFAULT 'LOCAL',
            remote_root_id TEXT,
            last_sync TEXT,
            delta_token TEXT,
            paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0,1)),
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (cloud_account_id, organization_id)
                REFERENCES cloud_accounts(id, organization_id)
        );
        CREATE TABLE cloud_folder_mappings (
            organization_id INTEGER NOT NULL,
            folder_id INTEGER NOT NULL,
            provider TEXT NOT NULL CHECK (provider IN ('ONEDRIVE','GOOGLE_DRIVE')),
            remote_id TEXT NOT NULL,
            remote_parent_id TEXT,
            remote_name TEXT NOT NULL,
            synced_at TEXT NOT NULL,
            cloud_account_id INTEGER,
            management_mode TEXT NOT NULL DEFAULT 'MANAGED'
                CHECK (management_mode IN ('MANAGED','ADOPTED')),
            PRIMARY KEY (organization_id, folder_id, provider),
            FOREIGN KEY (organization_id) REFERENCES organizations(id),
            FOREIGN KEY (folder_id) REFERENCES folders(id),
            FOREIGN KEY (cloud_account_id, organization_id)
                REFERENCES cloud_accounts(id, organization_id)
        );
        """
    )

    next_account_id = max(accounts, default=0) + 1
    ownership: dict[tuple[int, int], int] = {}
    copied_token_refs: set[str] = set()
    original_settings_account: dict[int, int | None] = {}
    shared_accounts: set[int] = set()

    for setting in settings_rows:
        organization_id = int(setting["organization_id"])
        old_account_id = setting.get("cloud_account_id")
        original_settings_account[organization_id] = (
            int(old_account_id) if old_account_id is not None else None
        )
        account = accounts.get(int(old_account_id)) if old_account_id else None
        valid = bool(
            account
            and setting.get("sync_mode") == account.get("provider")
            and setting.get("sync_mode") in {"ONEDRIVE", "GOOGLE_DRIVE"}
        )
        new_account_id = None
        if valid and account is not None:
            previous_owners = [key for key in ownership if key[1] == int(old_account_id)]
            token_ref = account.get("token_ref")
            can_keep_secret = not previous_owners and (
                not token_ref or token_ref not in copied_token_refs
            )
            if can_keep_secret:
                new_account_id = int(old_account_id)
                status = account.get("status") or "ACTIVE"
                access_token = account.get("access_token") or "TOKEN_STORE"
                refresh_token = account.get("refresh_token")
                preserved_ref = token_ref
            else:
                shared_accounts.add(int(old_account_id))
                new_account_id = next_account_id
                next_account_id += 1
                status = "REAUTH_REQUIRED"
                access_token = "TOKEN_STORE"
                refresh_token = "TOKEN_STORE"
                preserved_ref = None
            connection.execute(
                """
                INSERT INTO cloud_accounts (
                    id,organization_id,provider,email,display_name,access_token,
                    refresh_token,expires_at,status,created_at,token_ref
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    new_account_id, organization_id, account["provider"],
                    account.get("email"), account.get("display_name"),
                    access_token, refresh_token, account.get("expires_at"),
                    status, account.get("created_at") or "", preserved_ref,
                ),
            )
            ownership[(organization_id, int(old_account_id))] = new_account_id
            if preserved_ref:
                copied_token_refs.add(str(preserved_ref))

        connection.execute(
            """
            INSERT INTO cloud_settings (
                organization_id,cloud_account_id,sync_mode,remote_root_id,
                last_sync,delta_token,paused
            ) VALUES (?,?,?,?,?,?,?)
            """,
            (
                organization_id,
                new_account_id,
                setting.get("sync_mode") if new_account_id else "LOCAL",
                setting.get("remote_root_id") if new_account_id else None,
                setting.get("last_sync") if new_account_id else None,
                setting.get("delta_token") if new_account_id else None,
                int(setting.get("paused") or 0) if new_account_id else 0,
            ),
        )

    connection.execute(
        """
        INSERT OR IGNORE INTO cloud_settings (organization_id,sync_mode,paused)
        SELECT id,'LOCAL',0 FROM organizations
        """
    )

    for mapping in mapping_rows:
        organization_id = int(mapping["organization_id"])
        old_account_id = mapping.get("cloud_account_id")
        if old_account_id is None:
            old_account_id = original_settings_account.get(organization_id)
        new_account_id = ownership.get(
            (organization_id, int(old_account_id))
        ) if old_account_id is not None else None
        account = accounts.get(int(old_account_id)) if old_account_id else None
        folder = connection.execute(
            "SELECT 1 FROM folders WHERE id=? AND organization_id=?",
            (mapping["folder_id"], organization_id),
        ).fetchone()
        unlinked_legacy_mapping = (
            old_account_id is None
            and mapping.get("provider") in {"ONEDRIVE", "GOOGLE_DRIVE"}
        )
        if folder is None or (
            not unlinked_legacy_mapping
            and (
                new_account_id is None
                or account is None
                or mapping.get("provider") != account.get("provider")
            )
        ):
            continue
        connection.execute(
            """
            INSERT INTO cloud_folder_mappings (
                organization_id,folder_id,provider,remote_id,remote_parent_id,
                remote_name,synced_at,cloud_account_id,management_mode
            ) VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                organization_id, mapping["folder_id"], mapping["provider"],
                mapping["remote_id"], mapping.get("remote_parent_id"),
                mapping["remote_name"], mapping["synced_at"], new_account_id,
                mapping.get("management_mode") or "MANAGED",
            ),
        )

    all_token_refs = {
        str(account["token_ref"])
        for account in accounts.values() if account.get("token_ref")
    }
    orphan_token_refs = sorted(all_token_refs - copied_token_refs)
    if orphan_token_refs:
        connection.execute(
            """
            INSERT INTO app_settings(key,value) VALUES ('cloud.v21_orphan_token_refs',?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """,
            (json.dumps(orphan_token_refs),),
        )

    connection.executescript(
        """
        DROP TABLE cloud_folder_mappings_v20;
        DROP TABLE cloud_settings_v20;
        DROP TABLE cloud_accounts_v20;
        CREATE INDEX idx_cloud_accounts_provider
            ON cloud_accounts(provider,status);
        CREATE INDEX idx_cloud_accounts_organization
            ON cloud_accounts(organization_id,provider,status);
        CREATE INDEX idx_cloud_folder_remote
            ON cloud_folder_mappings(organization_id,provider,remote_id);
        CREATE INDEX idx_cloud_folder_account
            ON cloud_folder_mappings(organization_id,cloud_account_id,provider);
        CREATE UNIQUE INDEX idx_cloud_folder_account_remote
            ON cloud_folder_mappings(
                organization_id,cloud_account_id,provider,remote_id
            ) WHERE cloud_account_id IS NOT NULL;
        """
    )
    if shared_accounts:
        logger.warning(
            "Migration 21 isolou contas Cloud compartilhadas; reconexão exigida "
            "para organizações secundárias: %s",
            sorted(shared_accounts),
        )


def _upgrade_multicloud_workspace_v22(connection: sqlite3.Connection) -> None:
    """Catálogo remoto somente leitura e planos autorizáveis, sem tocar no GED."""
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS remote_mounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            cloud_account_id INTEGER NOT NULL,
            provider TEXT NOT NULL CHECK(provider IN ('ONEDRIVE','GOOGLE_DRIVE')),
            remote_root_id TEXT NOT NULL,
            remote_root_name TEXT NOT NULL,
            logical_mount_name TEXT NOT NULL,
            collection_key TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(status IN
                ('ACTIVE','SCANNING','STALE','DIVERGED','SYNCING','ERROR','DISCONNECTED')),
            created_at TEXT NOT NULL,
            last_scan_at TEXT,
            last_error TEXT,
            UNIQUE(organization_id,cloud_account_id,provider,remote_root_id),
            UNIQUE(id,organization_id),
            FOREIGN KEY(organization_id) REFERENCES organizations(id),
            FOREIGN KEY(cloud_account_id,organization_id)
                REFERENCES cloud_accounts(id,organization_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS remote_catalog_nodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            mount_id INTEGER NOT NULL,
            cloud_account_id INTEGER NOT NULL,
            provider TEXT NOT NULL,
            remote_id TEXT NOT NULL,
            remote_parent_id TEXT,
            logical_path TEXT NOT NULL,
            node_type TEXT NOT NULL CHECK(node_type IN ('FILE','FOLDER')),
            name TEXT NOT NULL,
            mime_type TEXT,
            size INTEGER NOT NULL DEFAULT 0 CHECK(size>=0),
            modified_at TEXT,
            provider_hash TEXT,
            version TEXT,
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE','MISSING','ERROR')),
            discovered_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            UNIQUE(mount_id,remote_id),
            UNIQUE(id,organization_id),
            FOREIGN KEY(mount_id,organization_id)
                REFERENCES remote_mounts(id,organization_id) ON DELETE CASCADE,
            FOREIGN KEY(cloud_account_id,organization_id)
                REFERENCES cloud_accounts(id,organization_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS logical_cloud_objects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            collection_key TEXT NOT NULL,
            logical_path TEXT NOT NULL,
            logical_name TEXT NOT NULL,
            object_type TEXT NOT NULL CHECK(object_type IN ('FILE','FOLDER')),
            identity_state TEXT NOT NULL CHECK(identity_state IN
                ('CANDIDATE_MATCH','VERIFIED_MATCH','DIVERGED','UNRELATED')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(organization_id,collection_key,logical_path),
            UNIQUE(id,organization_id),
            FOREIGN KEY(organization_id) REFERENCES organizations(id)
        );
        CREATE TABLE IF NOT EXISTS cloud_replicas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            logical_object_id INTEGER NOT NULL,
            mount_id INTEGER NOT NULL,
            catalog_node_id INTEGER NOT NULL,
            cloud_account_id INTEGER NOT NULL,
            provider TEXT NOT NULL,
            remote_id TEXT NOT NULL,
            provider_hash TEXT,
            verified_sha256 TEXT,
            replica_status TEXT NOT NULL DEFAULT 'PRESENT' CHECK(replica_status IN
                ('PRESENT','MISSING','DIVERGED','TRANSFERRING','ERROR')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(organization_id,cloud_account_id,provider,remote_id),
            FOREIGN KEY(logical_object_id,organization_id)
                REFERENCES logical_cloud_objects(id,organization_id) ON DELETE CASCADE,
            FOREIGN KEY(mount_id,organization_id)
                REFERENCES remote_mounts(id,organization_id) ON DELETE CASCADE,
            FOREIGN KEY(catalog_node_id,organization_id)
                REFERENCES remote_catalog_nodes(id,organization_id) ON DELETE CASCADE,
            FOREIGN KEY(cloud_account_id,organization_id)
                REFERENCES cloud_accounts(id,organization_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS multicloud_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            plan_uuid TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN
                ('DRAFT','AUTHORIZED','RUNNING','PARTIAL','COMPLETED','CANCELLED','INVALIDATED','ERROR')),
            created_at TEXT NOT NULL,
            authorized_at TEXT,
            authorized_by_user_id INTEGER,
            completed_at TEXT,
            last_error TEXT,
            UNIQUE(id,organization_id),
            FOREIGN KEY(organization_id) REFERENCES organizations(id),
            FOREIGN KEY(authorized_by_user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS multicloud_plan_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organization_id INTEGER NOT NULL,
            plan_id INTEGER NOT NULL,
            action_type TEXT NOT NULL CHECK(action_type IN
                ('CREATE_FOLDER','REPLICATE_FILE','MOVE_FILE','RENAME_FILE','UPDATE_REPLICA','DELETE_REPLICA')),
            source_replica_id INTEGER,
            target_mount_id INTEGER NOT NULL,
            target_parent_remote_id TEXT,
            logical_object_id INTEGER,
            risk_level TEXT NOT NULL CHECK(risk_level IN ('LOW','MEDIUM','HIGH')),
            reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PROPOSED' CHECK(status IN
                ('PROPOSED','AUTHORIZED','RUNNING','COMPLETED','SKIPPED','CONFLICT','ERROR')),
            idempotency_key TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            completed_at TEXT,
            last_error TEXT,
            FOREIGN KEY(plan_id,organization_id)
                REFERENCES multicloud_plans(id,organization_id) ON DELETE CASCADE,
            FOREIGN KEY(source_replica_id) REFERENCES cloud_replicas(id),
            FOREIGN KEY(target_mount_id,organization_id)
                REFERENCES remote_mounts(id,organization_id),
            FOREIGN KEY(logical_object_id) REFERENCES logical_cloud_objects(id)
        );
        CREATE INDEX IF NOT EXISTS idx_remote_mounts_org_status
            ON remote_mounts(organization_id,status);
        CREATE INDEX IF NOT EXISTS idx_remote_catalog_mount_path
            ON remote_catalog_nodes(mount_id,logical_path,status);
        CREATE INDEX IF NOT EXISTS idx_logical_cloud_collection
            ON logical_cloud_objects(organization_id,collection_key,identity_state);
        CREATE INDEX IF NOT EXISTS idx_cloud_replicas_object
            ON cloud_replicas(organization_id,logical_object_id,replica_status);
        CREATE INDEX IF NOT EXISTS idx_multicloud_actions_plan
            ON multicloud_plan_actions(plan_id,status,risk_level);
        """
    )
    now = connection.execute("SELECT datetime('now')").fetchone()[0]
    connection.execute(
        """
        INSERT OR IGNORE INTO organization_feature_settings
            (organization_id,feature_code,enabled,updated_by_user_id,updated_at)
        SELECT id,'multicloud_workspace',1,NULL,?
        FROM organizations WHERE profile_code IN ('PERSONAL','STUDENT')
        """,
        (now,),
    )

def _upgrade_validation_v23(connection):
    connection.executescript("""
CREATE TABLE IF NOT EXISTS validation_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organization_id INTEGER NOT NULL REFERENCES organizations(id),
    document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    delivery_id INTEGER REFERENCES document_deliveries(id) ON DELETE SET NULL,
    receipt_id INTEGER REFERENCES delivery_acknowledgement_receipts(id) ON DELETE SET NULL,
    public_token TEXT NOT NULL UNIQUE,
    human_code TEXT NOT NULL UNIQUE,
    artifact_type TEXT NOT NULL CHECK(artifact_type IN ('SIGNED_DOCUMENT','VISUAL_SIGNED_DOCUMENT','UNSIGNED_REGISTERED_DOCUMENT','DELIVERY_RECEIPT')),
    signature_type TEXT NOT NULL CHECK(signature_type IN ('NONE','VISUAL_HANDWRITTEN','A1_PADES')),
    logical_name_snapshot TEXT NOT NULL,
    protocol_snapshot TEXT,
    artifact_storage_ref TEXT,
    artifact_size INTEGER,
    final_sha256 TEXT,
    created_at TEXT NOT NULL,
    created_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    signed_at TEXT,
    payload_version INTEGER NOT NULL DEFAULT 1 CHECK(payload_version=1),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','ACTIVE','FAILED','REVOKED')),
    revoked_at TEXT,
    revoked_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    revocation_reason TEXT,
    publication_mode TEXT NOT NULL DEFAULT 'LOCAL_ONLY' CHECK(publication_mode IN ('LOCAL_ONLY','PUBLISHED')),
    publication_status TEXT NOT NULL DEFAULT 'NOT_PUBLISHED',
    locator_mode TEXT NOT NULL DEFAULT 'LOCAL' CHECK(locator_mode IN ('LOCAL','WEB')),
    base_url_snapshot TEXT,
    canonical_mime_type TEXT NOT NULL DEFAULT 'application/pdf' CHECK(canonical_mime_type='application/pdf'),
    CHECK(status NOT IN ('ACTIVE','REVOKED') OR
        (artifact_storage_ref IS NOT NULL AND artifact_size>0 AND length(final_sha256)=64 AND final_sha256 NOT GLOB '*[^0-9a-f]*')),
    CHECK(status!='REVOKED' OR (revoked_at IS NOT NULL AND length(revocation_reason)>0))
);
CREATE INDEX IF NOT EXISTS idx_validation_org_status ON validation_records(organization_id,status);
CREATE INDEX IF NOT EXISTS idx_validation_org_hash ON validation_records(organization_id,final_sha256);
CREATE INDEX IF NOT EXISTS idx_validation_document ON validation_records(organization_id,document_id);
CREATE TRIGGER IF NOT EXISTS validation_immutable
BEFORE UPDATE ON validation_records WHEN OLD.status IN ('ACTIVE','REVOKED') AND (
    NEW.public_token IS NOT OLD.public_token OR NEW.human_code IS NOT OLD.human_code OR
    NEW.organization_id IS NOT OLD.organization_id OR NEW.final_sha256 IS NOT OLD.final_sha256 OR
    NEW.artifact_storage_ref IS NOT OLD.artifact_storage_ref OR NEW.artifact_size IS NOT OLD.artifact_size OR
    NEW.logical_name_snapshot IS NOT OLD.logical_name_snapshot OR NEW.protocol_snapshot IS NOT OLD.protocol_snapshot OR
    NEW.signature_type IS NOT OLD.signature_type OR NEW.artifact_type IS NOT OLD.artifact_type OR
    NEW.created_at IS NOT OLD.created_at OR NEW.signed_at IS NOT OLD.signed_at OR
    NEW.locator_mode IS NOT OLD.locator_mode OR NEW.base_url_snapshot IS NOT OLD.base_url_snapshot OR
    NEW.payload_version IS NOT OLD.payload_version OR NEW.canonical_mime_type IS NOT OLD.canonical_mime_type)
BEGIN SELECT RAISE(ABORT,'Canonical validation metadata is immutable'); END;
CREATE TRIGGER IF NOT EXISTS validation_status_transition
BEFORE UPDATE OF status ON validation_records WHEN NOT (
    NEW.status=OLD.status OR (OLD.status='PENDING' AND NEW.status IN ('ACTIVE','FAILED')) OR
    (OLD.status='ACTIVE' AND NEW.status='REVOKED'))
BEGIN SELECT RAISE(ABORT,'Invalid validation status transition'); END;
CREATE TRIGGER IF NOT EXISTS validation_retain_record
BEFORE DELETE ON validation_records
BEGIN SELECT RAISE(ABORT,'Validation history cannot be deleted'); END;
    """)


def _execute_enterprise_script(connection, script):
    # executescript commits before executing: use complete statements to retain rollback.
    statement = ''
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ''
    if statement.strip():
        raise sqlite3.OperationalError('Incomplete enterprise migration SQL')


def _upgrade_enterprise_v24(connection):
    # Structural upgrade is the sole privileged path; ordinary repository writes remain blocked.
    for trigger in ('audit_log_no_update','audit_log_no_delete','document_uuid_immutable'):
        connection.execute(f'DROP TRIGGER IF EXISTS {trigger}')
    additions = {
        'organizations': {'public_uuid': 'TEXT'},
        'documents': {'public_uuid': 'TEXT'},
        'sync_jobs': {'actor_json': 'TEXT'},
        'document_deliveries': {'audit_actor_json': 'TEXT'},
        'document_delivery_items': {'source_document_uuid': 'TEXT'},
        'audit_log': {name: 'TEXT' for name in (
            'event_uuid', 'actor_username', 'actor_name', 'organization_name',
            'organization_uuid', 'instance_id', 'document_uuid', 'document_name',
            'source_type', 'sha256_before', 'sha256_after', 'details_json')},
    }
    for table, fields in additions.items():
        present = _columns(connection, table)
        for name, declaration in fields.items():
            if name not in present:
                connection.execute(f'ALTER TABLE {table} ADD COLUMN {name} {declaration}')
    for table in ('organizations', 'documents'):
        for row in connection.execute(f'SELECT id FROM {table} WHERE public_uuid IS NULL').fetchall():
            connection.execute(f'UPDATE {table} SET public_uuid=? WHERE id=?', (str(uuid4()), row[0]))
        connection.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS idx_{table}_public_uuid ON {table}(public_uuid)')
    for row in connection.execute('SELECT id FROM audit_log WHERE event_uuid IS NULL').fetchall():
        connection.execute('UPDATE audit_log SET event_uuid=? WHERE id=?', (str(uuid4()), row[0]))
    connection.execute("""UPDATE audit_log SET
        actor_username=COALESCE((SELECT username FROM users WHERE id=audit_log.user_id),'LEGACY_UNKNOWN'),
        actor_name=(SELECT display_name FROM users WHERE id=audit_log.user_id),
        organization_name=(SELECT name FROM organizations WHERE id=audit_log.organization_id),
        organization_uuid=(SELECT public_uuid FROM organizations WHERE id=audit_log.organization_id)
        WHERE actor_username IS NULL
    """)
    # Existing detached history cannot be assigned to an organization or actor retroactively.
    for row in connection.execute('SELECT h.*, d.organization_id, d.public_uuid, d.name, d.source_type, o.name AS org_name, o.public_uuid AS org_uuid FROM history h LEFT JOIN documents d ON d.id=h.document_id LEFT JOIN organizations o ON o.id=d.organization_id').fetchall():
        connection.execute('INSERT INTO audit_log(event_uuid,organization_id,action,target_type,target_id,description,created_at,actor_username,organization_name,organization_uuid,document_uuid,document_name,source_type) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (str(uuid4()), row['organization_id'], row['action'], 'document', row['document_id'],
             row['description'], row['created_at'], 'LEGACY_UNKNOWN', row['org_name'],
             row['org_uuid'], row['public_uuid'], row['name'], row['source_type']))
    connection.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_audit_event_uuid ON audit_log(event_uuid)')
    _execute_enterprise_script(connection, "\n-- Consolidated audit events retain snapshots independently from live documents.\nCREATE INDEX IF NOT EXISTS idx_audit_document ON audit_log(organization_id, document_uuid, created_at);\nCREATE INDEX IF NOT EXISTS idx_audit_instance ON audit_log(organization_id, instance_id, created_at);\nCREATE TRIGGER IF NOT EXISTS audit_log_no_update BEFORE UPDATE ON audit_log\nBEGIN SELECT RAISE(ABORT,'Consolidated audit events are immutable'); END;\nCREATE TRIGGER IF NOT EXISTS audit_log_no_delete BEFORE DELETE ON audit_log\nBEGIN SELECT RAISE(ABORT,'Consolidated audit events cannot be deleted'); END;\nCREATE TRIGGER IF NOT EXISTS document_uuid_immutable BEFORE UPDATE OF public_uuid ON documents\nWHEN NEW.public_uuid IS NOT OLD.public_uuid\nBEGIN SELECT RAISE(ABORT,'Document identity is immutable'); END;\nCREATE TRIGGER IF NOT EXISTS validation_links_immutable BEFORE UPDATE ON validation_records\nWHEN OLD.status IN ('ACTIVE','REVOKED') AND (\n (NEW.document_id IS NOT OLD.document_id AND NOT (NEW.document_id IS NULL AND OLD.document_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM documents WHERE id=OLD.document_id))) OR\n (NEW.delivery_id IS NOT OLD.delivery_id AND NOT (NEW.delivery_id IS NULL AND OLD.delivery_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM document_deliveries WHERE id=OLD.delivery_id))) OR\n (NEW.receipt_id IS NOT OLD.receipt_id AND NOT (NEW.receipt_id IS NULL AND OLD.receipt_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM delivery_acknowledgement_receipts WHERE id=OLD.receipt_id))) OR\n (NEW.created_by_user_id IS NOT OLD.created_by_user_id AND NOT (NEW.created_by_user_id IS NULL AND OLD.created_by_user_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM users WHERE id=OLD.created_by_user_id))))\nBEGIN SELECT RAISE(ABORT,'Historical validation links cannot be reassigned'); END;\nCREATE TRIGGER IF NOT EXISTS validation_revocation_immutable BEFORE UPDATE ON validation_records\nWHEN OLD.status='REVOKED' AND (NEW.revoked_at IS NOT OLD.revoked_at OR\n NEW.revoked_by_user_id IS NOT OLD.revoked_by_user_id OR NEW.revocation_reason IS NOT OLD.revocation_reason)\nBEGIN SELECT RAISE(ABORT,'Revocation evidence is immutable'); END;\n")


def _upgrade_multicloud_operations_v25(connection):
    # Preserve historical jobs while allowing remote-only jobs to outlive documents.
    connection.execute("ALTER TABLE sync_jobs RENAME TO sync_jobs_v24")
    connection.execute("""CREATE TABLE sync_jobs (
        actor_json TEXT, id INTEGER PRIMARY KEY AUTOINCREMENT, document_id INTEGER,
        operation TEXT NOT NULL, provider TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING',
        attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT, created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL, organization_id INTEGER, cloud_account_id INTEGER,
        mount_id INTEGER, remote_id TEXT, next_attempt_at TEXT,
        FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE)""")
    connection.execute("""INSERT INTO sync_jobs(actor_json,id,document_id,operation,provider,status,attempts,last_error,created_at,updated_at)
        SELECT actor_json,id,document_id,operation,provider,status,attempts,last_error,created_at,updated_at FROM sync_jobs_v24""")
    connection.execute("DROP TABLE sync_jobs_v24")
    connection.execute("CREATE INDEX idx_sync_jobs_status ON sync_jobs(status,created_at)")
    connection.execute("CREATE INDEX idx_sync_jobs_document ON sync_jobs(document_id)")
    connection.execute("""CREATE TABLE IF NOT EXISTS cloud_deletion_tombstones (
        id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id INTEGER NOT NULL,
        cloud_account_id INTEGER NOT NULL, provider TEXT NOT NULL, mount_id INTEGER NOT NULL,
        remote_id TEXT NOT NULL, collection_key TEXT NOT NULL, logical_path TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'PENDING', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        UNIQUE(organization_id,cloud_account_id,provider,mount_id,remote_id))""")



def _upgrade_document_cloud_links_v26(connection):
    if 'document_uuid' not in _columns(connection, 'cloud_deletion_tombstones'):
        connection.execute('ALTER TABLE cloud_deletion_tombstones ADD COLUMN document_uuid TEXT')
    connection.execute('''CREATE TABLE IF NOT EXISTS cloud_account_sync_state (
        organization_id INTEGER NOT NULL, cloud_account_id INTEGER NOT NULL,
        last_success TEXT, PRIMARY KEY(organization_id,cloud_account_id))''')
    connection.execute("""CREATE TABLE IF NOT EXISTS document_cloud_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id INTEGER NOT NULL,
        document_id INTEGER NOT NULL, document_uuid TEXT NOT NULL,
        cloud_account_id INTEGER NOT NULL, provider TEXT NOT NULL, mount_id INTEGER NOT NULL,
        remote_id TEXT NOT NULL, verified_sha256 TEXT NOT NULL, remote_version TEXT,
        verified_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'VERIFIED',
        UNIQUE(organization_id,cloud_account_id,provider,remote_id),
            FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE)""")

def _upgrade_document_events_v27(connection):
    connection.execute('''CREATE TABLE IF NOT EXISTS document_sync_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, event_uuid TEXT NOT NULL UNIQUE,
        organization_id INTEGER NOT NULL, document_id INTEGER NOT NULL, document_uuid TEXT NOT NULL,
        actor_json TEXT NOT NULL, operation TEXT NOT NULL, previous_state_json TEXT NOT NULL,
        requested_change_json TEXT NOT NULL, expected_version TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'PENDING', created_at TEXT NOT NULL,
        FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE RESTRICT)''')
    connection.execute('''CREATE UNIQUE INDEX IF NOT EXISTS idx_document_sync_events_active
        ON document_sync_events(organization_id,document_id)
        WHERE status IN ('PENDING','RUNNING','SUSPENDED','CONFLICT')''')
    connection.execute('''CREATE TABLE IF NOT EXISTS document_sync_event_jobs (
        event_id INTEGER NOT NULL, job_id INTEGER NOT NULL UNIQUE,
        PRIMARY KEY(event_id,job_id), FOREIGN KEY(event_id) REFERENCES document_sync_events(id),
        FOREIGN KEY(job_id) REFERENCES sync_jobs(id))''')

def _upgrade_user_preferences_v29(connection):
    connection.execute("""CREATE TABLE IF NOT EXISTS user_preferences (
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        language TEXT NOT NULL DEFAULT 'pt_BR'
            CHECK (language IN ('pt_BR', 'en', 'es'))
    )""")

def _upgrade_user_preferences_v33(connection):
    # Tolerate partial legacy fixtures/databases that were stamped with an
    # earlier schema version without carrying the preferences table.
    _upgrade_user_preferences_v29(connection)
    columns = _columns(connection, "user_preferences")
    if "theme" not in columns:
        connection.execute("ALTER TABLE user_preferences ADD COLUMN theme TEXT NOT NULL DEFAULT 'system' CHECK(theme IN ('system','light','dark'))")
    if "accent_color" not in columns:
        connection.execute("ALTER TABLE user_preferences ADD COLUMN accent_color TEXT NOT NULL DEFAULT 'blue' CHECK(accent_color IN ('blue','green','violet'))")

def _upgrade_departments_v30(connection):
    connection.execute("""CREATE TABLE IF NOT EXISTS departments (
        id INTEGER PRIMARY KEY, organization_id INTEGER NOT NULL REFERENCES organizations(id),
        name TEXT NOT NULL COLLATE NOCASE, manager_user_id INTEGER,
        UNIQUE(organization_id, name), UNIQUE(id, organization_id),
        FOREIGN KEY(organization_id, manager_user_id) REFERENCES organization_members(organization_id, user_id)
    )""")
    connection.execute("""CREATE TABLE IF NOT EXISTS department_members (
        organization_id INTEGER NOT NULL, department_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
        PRIMARY KEY(organization_id, user_id),
        FOREIGN KEY(department_id, organization_id) REFERENCES departments(id, organization_id),
        FOREIGN KEY(organization_id, user_id) REFERENCES organization_members(organization_id, user_id)
    )""")

def _upgrade_studio_drafts_v31(connection):
    connection.execute("""CREATE TABLE IF NOT EXISTS studio_drafts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        organization_id INTEGER NOT NULL REFERENCES organizations(id),
        name TEXT NOT NULL COLLATE NOCASE,
        pattern_json TEXT NOT NULL,
        bindings_json TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1 CHECK (revision > 0),
        updated_at TEXT NOT NULL,
        updated_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        UNIQUE (organization_id, name)
    )""")

def _upgrade_document_patterns_v32(connection):
    connection.executescript('''
    CREATE TABLE IF NOT EXISTS document_patterns (
      id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id INTEGER NOT NULL,
      pattern_key TEXT NOT NULL, version INTEGER NOT NULL, definition_json TEXT NOT NULL,
      definition_sha256 TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('ACTIVE','INACTIVE')),
      published_by INTEGER, published_at TEXT NOT NULL, UNIQUE(organization_id,pattern_key,version));
    CREATE INDEX IF NOT EXISTS idx_document_patterns_active
      ON document_patterns(organization_id,status,pattern_key);
    CREATE TABLE IF NOT EXISTS document_classifications (
      document_id INTEGER PRIMARY KEY, organization_id INTEGER NOT NULL,
      original_code TEXT NOT NULL, pattern_id INTEGER NOT NULL, pattern_version INTEGER NOT NULL,
      indices_json TEXT NOT NULL, metadata_json TEXT NOT NULL, index_origins_json TEXT NOT NULL,
      destination_folder_id INTEGER NOT NULL, created_by INTEGER, created_at TEXT NOT NULL,
      FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE RESTRICT,
      FOREIGN KEY(pattern_id) REFERENCES document_patterns(id) ON DELETE RESTRICT);
    CREATE INDEX IF NOT EXISTS idx_document_classifications_org
      ON document_classifications(organization_id,created_at);
    CREATE TRIGGER IF NOT EXISTS document_pattern_definition_immutable
      BEFORE UPDATE ON document_patterns
      WHEN NEW.organization_id IS NOT OLD.organization_id OR NEW.pattern_key IS NOT OLD.pattern_key
        OR NEW.version IS NOT OLD.version OR NEW.definition_json IS NOT OLD.definition_json
        OR NEW.definition_sha256 IS NOT OLD.definition_sha256 OR NEW.published_by IS NOT OLD.published_by
        OR NEW.published_at IS NOT OLD.published_at
      BEGIN SELECT RAISE(ABORT,'Published pattern definitions are immutable'); END;
    CREATE TRIGGER IF NOT EXISTS document_pattern_no_delete
      BEFORE DELETE ON document_patterns
      BEGIN SELECT RAISE(ABORT,'Published pattern history cannot be deleted'); END;
    CREATE TRIGGER IF NOT EXISTS document_classification_no_update
      BEFORE UPDATE ON document_classifications
      BEGIN SELECT RAISE(ABORT,'Document classification snapshots are immutable'); END;
    CREATE TRIGGER IF NOT EXISTS document_classification_no_delete
      BEFORE DELETE ON document_classifications
      BEGIN SELECT RAISE(ABORT,'Document classification snapshots cannot be deleted'); END;
    ''')

def _upgrade_document_pattern_bindings_v34(connection):
    """Persist routing bindings for the original typed pattern contract."""
    connection.executescript('''
    CREATE TABLE IF NOT EXISTS document_pattern_bindings (
      pattern_id INTEGER PRIMARY KEY,
      organization_id INTEGER NOT NULL,
      bindings_json TEXT NOT NULL,
      FOREIGN KEY(pattern_id) REFERENCES document_patterns(id) ON DELETE RESTRICT);
    CREATE INDEX IF NOT EXISTS idx_document_pattern_bindings_org
      ON document_pattern_bindings(organization_id,pattern_id);
    CREATE TRIGGER IF NOT EXISTS document_pattern_bindings_no_update
      BEFORE UPDATE ON document_pattern_bindings
      BEGIN SELECT RAISE(ABORT,'Published pattern bindings are immutable'); END;
    CREATE TRIGGER IF NOT EXISTS document_pattern_bindings_no_delete
      BEFORE DELETE ON document_pattern_bindings
      BEGIN SELECT RAISE(ABORT,'Published pattern bindings cannot be deleted'); END;
    ''')

def _upgrade_theme_choices_v35(connection):
    """Extend theme choices while preserving every existing preference row."""
    # Some supported v33 databases were created before preferences existed.
    # Create the v33 table first so this additive theme migration can preserve
    # the same upgrade path for both complete and minimal legacy databases.
    has_preferences = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_preferences'"
    ).fetchone()
    if not has_preferences:
        _upgrade_user_preferences_v33(connection)
    connection.executescript('''
    CREATE TABLE IF NOT EXISTS user_preferences_smartfile (
      user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
      language TEXT NOT NULL DEFAULT 'pt_BR' CHECK(language IN ('pt_BR','en','es')),
      theme TEXT NOT NULL DEFAULT 'system' CHECK(theme IN ('system','smartfile','light','dark')),
      accent_color TEXT NOT NULL DEFAULT 'blue' CHECK(accent_color IN ('blue','green','violet')));
    INSERT OR IGNORE INTO user_preferences_smartfile(user_id,language,theme,accent_color)
      SELECT user_id,language,theme,accent_color FROM user_preferences;
    DROP TABLE user_preferences;
    ALTER TABLE user_preferences_smartfile RENAME TO user_preferences;
    ''')

def _upgrade_searchable_classifications_v36(connection):
    """Store the explicitly searchable metadata keys with each immutable snapshot."""
    if not connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='document_classifications'"
    ).fetchone():
        # Minimal legacy fixtures can omit the optional Studio subsystem entirely.
        return
    if 'searchable_fields_json' not in _columns(connection, 'document_classifications'):
        connection.execute("ALTER TABLE document_classifications ADD COLUMN searchable_fields_json TEXT NOT NULL DEFAULT '[]'")

def _upgrade_classified_document_purge_v37(connection):
    """Track irreversible file-content removal while retaining immutable snapshots."""
    if 'purged_at' not in _columns(connection, 'documents'):
        connection.execute("ALTER TABLE documents ADD COLUMN purged_at TEXT")

def _upgrade_studio_jsonc_source_v38(connection):
    """Keep editable JSONC beside strict JSON for older application readers."""
    if not connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_drafts'"
    ).fetchone():
        return
    if 'pattern_source' not in _columns(connection, 'studio_drafts'):
        connection.execute("ALTER TABLE studio_drafts ADD COLUMN pattern_source TEXT")

def migrate(connection: sqlite3.Connection, schema_path: Path) -> int:
    """Cria o schema mínimo ou atualiza bancos legados sem perder documentos."""
    try:
        current = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if current > CURRENT_SCHEMA_VERSION:
            raise DatabaseError(
                f"Banco versão {current} é mais novo que a aplicação ({CURRENT_SCHEMA_VERSION})."
            )
        if current == 0 and not _has_user_tables(connection):
            connection.executescript(schema_path.read_text(encoding="utf-8"))
            connection.execute(f"PRAGMA user_version = {CURRENT_SCHEMA_VERSION}")
            connection.commit()
            return CURRENT_SCHEMA_VERSION

        if current == 0:
            _create_legacy_tables(connection)
            current = 1
        if current < CURRENT_SCHEMA_VERSION:
            if current < 21:
                _upgrade_documents(connection)
                _upgrade_organizations(connection)
                _upgrade_cloud(connection)
                _upgrade_auth(connection)
                _upgrade_administration(connection)
                _upgrade_system_administrator(connection)
                _upgrade_password_recovery(connection)
                _upgrade_storage_quotas(connection)
                _upgrade_cloud_organization_structure(connection)
                _upgrade_cloud_folder_adoption(connection)
                _upgrade_profile_resources(connection)
                _upgrade_business_feature_policy(connection)
                _upgrade_corporate_transport_jobs(connection)
                _upgrade_transport_targets(connection)
                _upgrade_document_delivery(connection)
                _upgrade_delivery_acknowledgement_receipts(connection)
                _upgrade_integrity_and_cloud_ownership_v21(connection)
            if current < 22:
                _upgrade_multicloud_workspace_v22(connection)
            if current < 23:
                _upgrade_validation_v23(connection)
            if current < 24:
                if not connection.in_transaction:
                    connection.execute("BEGIN IMMEDIATE")
                _upgrade_enterprise_v24(connection)
            if current < 25:
                if not connection.in_transaction:
                    connection.execute("BEGIN IMMEDIATE")
                _upgrade_multicloud_operations_v25(connection)
            if current < 26:
                if not connection.in_transaction:
                    connection.execute("BEGIN IMMEDIATE")
                _upgrade_document_cloud_links_v26(connection)
            if current < 27:
                if not connection.in_transaction:
                    connection.execute("BEGIN IMMEDIATE")
                _upgrade_document_events_v27(connection)
            if current < 28:
                if 'usage_type' not in _columns(connection, 'organizations'):
                    connection.execute("ALTER TABLE organizations ADD COLUMN usage_type TEXT NOT NULL DEFAULT 'INDIVIDUAL'")
                    connection.execute("UPDATE organizations SET usage_type='ORGANIZATION' WHERE profile_code='BUSINESS'")
            if current < 29:
                _upgrade_user_preferences_v29(connection)
            if current < 30:
                _upgrade_departments_v30(connection)
            if current < 31:
                _upgrade_studio_drafts_v31(connection)
            if current < 32:
                _upgrade_document_patterns_v32(connection)
            if current < 33:
                _upgrade_user_preferences_v33(connection)
            if current < 34:
                _upgrade_document_pattern_bindings_v34(connection)
            if current < 35:
                _upgrade_theme_choices_v35(connection)
            if current < 36:
                _upgrade_searchable_classifications_v36(connection)
            if current < 37:
                _upgrade_classified_document_purge_v37(connection)
            if current < 38:
                _upgrade_studio_jsonc_source_v38(connection)
            connection.execute(
                "UPDATE documents SET source_path = path WHERE source_path IS NULL"
            )
            connection.execute(f"PRAGMA user_version = {CURRENT_SCHEMA_VERSION}")
            connection.commit()
            logger.info("Banco atualizado para versão %s", CURRENT_SCHEMA_VERSION)
        return CURRENT_SCHEMA_VERSION
    except (sqlite3.Error, OSError) as exc:
        connection.rollback()
        raise DatabaseError(f"Falha ao executar migrations: {exc}") from exc
