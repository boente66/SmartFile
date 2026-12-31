CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT,
    slug TEXT NOT NULL UNIQUE,
    public_uuid TEXT UNIQUE DEFAULT (lower(hex(randomblob(16)))),
    icon TEXT,
    color TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    archived_at TEXT,
    template_code TEXT NOT NULL DEFAULT 'EMPTY',
    usage_type TEXT NOT NULL DEFAULT 'INDIVIDUAL',
    profile_code TEXT NOT NULL DEFAULT 'EMPTY',
    storage_plan_code TEXT NOT NULL DEFAULT 'PERSONAL_10GB',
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

CREATE TABLE IF NOT EXISTS cloud_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organization_id INTEGER NOT NULL,
    provider TEXT NOT NULL CHECK (provider IN ('ONEDRIVE', 'GOOGLE_DRIVE')),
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
    ,avatar_path TEXT
    ,avatar_initials TEXT
    ,avatar_color TEXT
    ,must_change_password INTEGER NOT NULL DEFAULT 0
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

CREATE TABLE IF NOT EXISTS organization_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organization_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('OWNER', 'ADMIN', 'EDITOR', 'VIEWER')),
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    invited_by_user_id INTEGER,
    joined_at TEXT,
    deactivated_at TEXT,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    UNIQUE (organization_id, user_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    organization_id INTEGER,
    action TEXT NOT NULL,
    target_type TEXT,
    target_id INTEGER,
    description TEXT,
    created_at TEXT NOT NULL,
    event_uuid TEXT UNIQUE,
    actor_username TEXT,
    actor_name TEXT,
    organization_name TEXT,
    organization_uuid TEXT,
    instance_id TEXT,
    document_uuid TEXT,
    document_name TEXT,
    source_type TEXT,
    sha256_before TEXT,
    sha256_after TEXT,
    details_json TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (organization_id) REFERENCES organizations(id)
);

CREATE TABLE IF NOT EXISTS organization_transport_targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organization_id INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('NAS','HTTPS','LAN')),
    endpoint TEXT NOT NULL,
    credential_ref TEXT,
    verify_tls INTEGER NOT NULL DEFAULT 1 CHECK (verify_tls IN (0,1)),
    fingerprint TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','RETIRED')),
    created_by_user_id INTEGER,
    created_at TEXT NOT NULL,
    retired_at TEXT,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (created_by_user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS organization_transport_settings (
    organization_id INTEGER PRIMARY KEY,
    mode TEXT NOT NULL DEFAULT 'LOCAL' CHECK (mode IN ('LOCAL','NAS','HTTPS','LAN')),
    endpoint TEXT,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0,1)),
    verify_tls INTEGER NOT NULL DEFAULT 1 CHECK (verify_tls IN (0,1)),
    credential_ref TEXT,
    current_target_id INTEGER,
    updated_by_user_id INTEGER,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (updated_by_user_id) REFERENCES users(id),
    FOREIGN KEY (current_target_id) REFERENCES organization_transport_targets(id)
);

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

CREATE TABLE IF NOT EXISTS transport_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organization_id INTEGER NOT NULL,
    document_id INTEGER NOT NULL,
    operation TEXT NOT NULL CHECK (operation IN ('UPLOAD','DELETE')),
    transport_mode TEXT NOT NULL CHECK (transport_mode IN ('NAS','HTTPS','LAN')),
    transport_target_id INTEGER,
    reconciliation_status TEXT NOT NULL DEFAULT 'RESOLVED'
        CHECK (reconciliation_status IN ('RESOLVED','NEEDS_RECONCILIATION')),
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','RUNNING','RETRY','COMPLETED','FAILED','CANCELLED')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    last_error TEXT,
    remote_path TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (transport_target_id) REFERENCES organization_transport_targets(id)
);

CREATE TABLE IF NOT EXISTS document_requests (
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

CREATE TABLE IF NOT EXISTS document_request_documents (
    request_id INTEGER NOT NULL,
    document_id INTEGER NOT NULL,
    linked_by_user_id INTEGER,
    created_at TEXT NOT NULL,
    PRIMARY KEY (request_id, document_id),
    FOREIGN KEY (request_id) REFERENCES document_requests(id) ON DELETE CASCADE,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
    FOREIGN KEY (linked_by_user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS document_deliveries (
    audit_actor_json TEXT,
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
    source_document_uuid TEXT,
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_uuid TEXT NOT NULL UNIQUE,
    delivery_id INTEGER NOT NULL,
    document_id INTEGER,
    logical_name TEXT NOT NULL,
    size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    transfer_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (transfer_status IN ('PENDING','SENDING','RECEIVED','VERIFIED','FAILED')),
    received_path TEXT,
    sent_at TEXT,
    received_at TEXT,
    FOREIGN KEY (delivery_id) REFERENCES document_deliveries(id) ON DELETE CASCADE,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE SET NULL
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

CREATE INDEX IF NOT EXISTS idx_delivery_org_direction_status ON document_deliveries(organization_id, direction, status);
CREATE INDEX IF NOT EXISTS idx_delivery_retry ON document_deliveries(status, next_attempt_at);
CREATE INDEX IF NOT EXISTS idx_delivery_items_delivery ON document_delivery_items(delivery_id);
CREATE INDEX IF NOT EXISTS idx_delivery_history_request ON delivery_history(request_id, created_at);

CREATE TABLE IF NOT EXISTS delivery_acknowledgement_receipts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_uuid TEXT NOT NULL UNIQUE,
    delivery_id INTEGER NOT NULL UNIQUE,
    organization_id INTEGER NOT NULL,
    signer_user_id INTEGER,
    signer_username TEXT NOT NULL,
    signature_method TEXT NOT NULL CHECK (signature_method IN ('DRAWN','IMPORTED_IMAGE')),
    direction TEXT NOT NULL CHECK (direction IN ('LOCAL','REMOTE')),
    pdf_path TEXT,
    size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('CREATED','QUEUED','SENDING','RECEIVING','VERIFIED','FAILED')),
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

CREATE TABLE IF NOT EXISTS cloud_settings (
    organization_id INTEGER PRIMARY KEY,
    cloud_account_id INTEGER,
    sync_mode TEXT NOT NULL DEFAULT 'LOCAL',
    remote_root_id TEXT,
    last_sync TEXT,
    delta_token TEXT,
    paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)),
    FOREIGN KEY (organization_id) REFERENCES organizations(id),
    FOREIGN KEY (cloud_account_id, organization_id)
        REFERENCES cloud_accounts(id, organization_id)
);

CREATE TABLE IF NOT EXISTS cloud_folder_mappings (
    organization_id INTEGER NOT NULL,
    folder_id INTEGER NOT NULL,
    provider TEXT NOT NULL CHECK (provider IN ('ONEDRIVE', 'GOOGLE_DRIVE')),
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

INSERT INTO organizations (
    name, description, slug, icon, color, created_at, updated_at, is_default, status
) SELECT 'Minha Organização', 'Organização padrão do SmartFile', 'minha-organizacao',
         'organization', '#2563eb', datetime('now'), datetime('now'), 1, 'ACTIVE'
WHERE NOT EXISTS (SELECT 1 FROM organizations);

INSERT OR IGNORE INTO app_settings (key, value)
SELECT 'active_organization_id', CAST(id AS TEXT)
FROM organizations WHERE is_default = 1 ORDER BY id LIMIT 1;

CREATE TABLE IF NOT EXISTS documents (
    public_uuid TEXT UNIQUE DEFAULT (lower(hex(randomblob(16)))),    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    original_name TEXT NOT NULL,
    path TEXT NOT NULL UNIQUE,
    source_path TEXT,
    storage_path TEXT,
    internal_name TEXT,
    managed INTEGER NOT NULL DEFAULT 0 CHECK (managed IN (0, 1)),
    extension TEXT NOT NULL,
    file_type TEXT NOT NULL,
    size INTEGER NOT NULL DEFAULT 0,
    checksum TEXT NOT NULL,
    category TEXT,
    description TEXT,
    favorite INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'TRASHED')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_accessed_at TEXT,
    organization_id INTEGER NOT NULL DEFAULT 1 REFERENCES organizations(id),
    folder_id INTEGER REFERENCES folders(id)
    ,cloud_status TEXT NOT NULL DEFAULT 'LOCAL_ONLY'
    ,cloud_provider TEXT
    ,remote_id TEXT
    ,remote_version TEXT
    ,last_synced_at TEXT
    ,source_type TEXT NOT NULL DEFAULT 'IMPORT'
    ,tags TEXT
    ,document_date TEXT
    ,notes TEXT
    ,purged_at TEXT
);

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

INSERT OR IGNORE INTO storage_plans
    (code, name, quota_bytes, description, is_active, created_at, updated_at)
VALUES
    ('PERSONAL_10GB', 'Pessoal 10 GB', 10737418240, 'Cota lógica pessoal de 10 GB', 1, datetime('now'), datetime('now')),
    ('STUDENT_20GB', 'Estudante 20 GB', 21474836480, 'Cota lógica estudantil de 20 GB', 1, datetime('now'), datetime('now')),
    ('BUSINESS_60GB', 'Empresarial 60 GB', 64424509440, 'Cota lógica empresarial de 60 GB', 1, datetime('now'), datetime('now'));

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

INSERT OR IGNORE INTO organization_storage
    (organization_id, storage_plan_id, quota_bytes, used_bytes, reserved_bytes, created_at, updated_at)
SELECT o.id, p.id, p.quota_bytes, 0, 0, datetime('now'), datetime('now')
FROM organizations o JOIN storage_plans p ON p.code='PERSONAL_10GB';

CREATE TABLE IF NOT EXISTS sync_jobs (
    actor_json TEXT,    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER,
    operation TEXT NOT NULL,
    provider TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    organization_id INTEGER,
    cloud_account_id INTEGER,
    mount_id INTEGER,
    remote_id TEXT,
    next_attempt_at TEXT,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS cloud_deletion_tombstones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organization_id INTEGER NOT NULL,
    cloud_account_id INTEGER NOT NULL,
    provider TEXT NOT NULL,
    mount_id INTEGER NOT NULL,
    remote_id TEXT NOT NULL,
    collection_key TEXT NOT NULL,
    logical_path TEXT NOT NULL,
    document_uuid TEXT,
    status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(organization_id, cloud_account_id, provider, mount_id, remote_id)
);

INSERT OR IGNORE INTO cloud_settings (organization_id, sync_mode, paused)
SELECT id, 'LOCAL', 0 FROM organizations;

CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER,
    action TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL
);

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
CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_id_organization
    ON documents(id, organization_id);
CREATE INDEX IF NOT EXISTS idx_documents_cloud_status ON documents(cloud_status);
CREATE INDEX IF NOT EXISTS idx_history_document ON history(document_id);
CREATE INDEX IF NOT EXISTS idx_organizations_status ON organizations(status);
CREATE INDEX IF NOT EXISTS idx_folders_organization ON folders(organization_id);
CREATE INDEX IF NOT EXISTS idx_folders_parent ON folders(parent_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_folders_sibling_name
    ON folders(organization_id, COALESCE(parent_id, 0), lower(name))
    WHERE status = 'ACTIVE';
CREATE INDEX IF NOT EXISTS idx_sync_jobs_status ON sync_jobs(status, created_at);
CREATE INDEX IF NOT EXISTS idx_sync_jobs_document ON sync_jobs(document_id);
CREATE INDEX IF NOT EXISTS idx_cloud_accounts_provider ON cloud_accounts(provider, status);
CREATE INDEX IF NOT EXISTS idx_cloud_accounts_organization
    ON cloud_accounts(organization_id, provider, status);
CREATE INDEX IF NOT EXISTS idx_cloud_folder_remote
    ON cloud_folder_mappings(organization_id, provider, remote_id);
CREATE INDEX IF NOT EXISTS idx_cloud_folder_account
    ON cloud_folder_mappings(organization_id, cloud_account_id, provider);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cloud_folder_account_remote
    ON cloud_folder_mappings(organization_id, cloud_account_id, provider, remote_id)
    WHERE cloud_account_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, revoked_at);
CREATE INDEX IF NOT EXISTS idx_password_recovery_user
    ON password_recovery_codes(user_id, used_at, expires_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_password_recovery_lookup
    ON password_recovery_codes(user_id, code_lookup);
CREATE INDEX IF NOT EXISTS idx_members_user ON organization_members(user_id, status);
CREATE INDEX IF NOT EXISTS idx_members_organization ON organization_members(organization_id, status);
CREATE INDEX IF NOT EXISTS idx_audit_organization ON audit_log(organization_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_storage_reservations_status ON storage_reservations(status, expires_at);
CREATE INDEX IF NOT EXISTS idx_storage_reservations_organization ON storage_reservations(organization_id, status);
CREATE INDEX IF NOT EXISTS idx_documents_source_type ON documents(source_type);
CREATE INDEX IF NOT EXISTS idx_document_requests_org_status_due
    ON document_requests(organization_id, status, due_at);
CREATE INDEX IF NOT EXISTS idx_organization_features_enabled
    ON organization_feature_settings(organization_id, enabled, feature_code);
CREATE INDEX IF NOT EXISTS idx_transport_jobs_status
    ON transport_jobs(status, attempts, created_at, id);
CREATE INDEX IF NOT EXISTS idx_transport_jobs_organization
    ON transport_jobs(organization_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_transport_jobs_document
    ON transport_jobs(document_id, operation, status);
CREATE INDEX IF NOT EXISTS idx_transport_jobs_created
    ON transport_jobs(created_at, id);
CREATE INDEX IF NOT EXISTS idx_transport_jobs_target
    ON transport_jobs(transport_target_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_transport_jobs_reconciliation
    ON transport_jobs(organization_id, reconciliation_status, status);
CREATE UNIQUE INDEX IF NOT EXISTS idx_transport_jobs_active_operation
    ON transport_jobs(organization_id, document_id, operation)
    WHERE status IN ('PENDING','RUNNING','RETRY');
CREATE INDEX IF NOT EXISTS idx_transport_targets_organization
    ON organization_transport_targets(organization_id, status, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_transport_targets_one_active
    ON organization_transport_targets(organization_id) WHERE status='ACTIVE';
CREATE INDEX IF NOT EXISTS idx_documents_smart_search
    ON documents(organization_id, status, file_type, source_type, created_at);
CREATE INDEX IF NOT EXISTS idx_documents_org_category
    ON documents(organization_id, category COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_documents_org_favorite
    ON documents(organization_id, favorite, status);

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


-- Consolidated audit events retain snapshots independently from live documents.
CREATE INDEX IF NOT EXISTS idx_audit_document ON audit_log(organization_id, document_uuid, created_at);
CREATE INDEX IF NOT EXISTS idx_audit_instance ON audit_log(organization_id, instance_id, created_at);
CREATE TRIGGER IF NOT EXISTS audit_log_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT,'Consolidated audit events are immutable'); END;
CREATE TRIGGER IF NOT EXISTS audit_log_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT,'Consolidated audit events cannot be deleted'); END;
CREATE TRIGGER IF NOT EXISTS document_uuid_immutable BEFORE UPDATE OF public_uuid ON documents
WHEN NEW.public_uuid IS NOT OLD.public_uuid
BEGIN SELECT RAISE(ABORT,'Document identity is immutable'); END;
CREATE TRIGGER IF NOT EXISTS validation_links_immutable BEFORE UPDATE ON validation_records
WHEN OLD.status IN ('ACTIVE','REVOKED') AND (
 (NEW.document_id IS NOT OLD.document_id AND NOT (NEW.document_id IS NULL AND OLD.document_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM documents WHERE id=OLD.document_id))) OR
 (NEW.delivery_id IS NOT OLD.delivery_id AND NOT (NEW.delivery_id IS NULL AND OLD.delivery_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM document_deliveries WHERE id=OLD.delivery_id))) OR
 (NEW.receipt_id IS NOT OLD.receipt_id AND NOT (NEW.receipt_id IS NULL AND OLD.receipt_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM delivery_acknowledgement_receipts WHERE id=OLD.receipt_id))) OR
 (NEW.created_by_user_id IS NOT OLD.created_by_user_id AND NOT (NEW.created_by_user_id IS NULL AND OLD.created_by_user_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM users WHERE id=OLD.created_by_user_id))))
BEGIN SELECT RAISE(ABORT,'Historical validation links cannot be reassigned'); END;
CREATE TRIGGER IF NOT EXISTS validation_revocation_immutable BEFORE UPDATE ON validation_records
WHEN OLD.status='REVOKED' AND (NEW.revoked_at IS NOT OLD.revoked_at OR
 NEW.revoked_by_user_id IS NOT OLD.revoked_by_user_id OR NEW.revocation_reason IS NOT OLD.revocation_reason)
BEGIN SELECT RAISE(ABORT,'Revocation evidence is immutable'); END;

-- Vínculos verificados por conteúdo, preservados independentemente do catálogo derivado.
CREATE TABLE IF NOT EXISTS document_cloud_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id INTEGER NOT NULL,
    document_id INTEGER NOT NULL, document_uuid TEXT NOT NULL,
    cloud_account_id INTEGER NOT NULL, provider TEXT NOT NULL, mount_id INTEGER NOT NULL,
    remote_id TEXT NOT NULL, verified_sha256 TEXT NOT NULL, remote_version TEXT,
    verified_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'VERIFIED',
    UNIQUE(organization_id,cloud_account_id,provider,remote_id),
    FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS cloud_account_sync_state (
    organization_id INTEGER NOT NULL, cloud_account_id INTEGER NOT NULL,
    last_success TEXT, PRIMARY KEY(organization_id,cloud_account_id)
);

CREATE TABLE IF NOT EXISTS document_sync_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, event_uuid TEXT NOT NULL UNIQUE,
    organization_id INTEGER NOT NULL, document_id INTEGER NOT NULL, document_uuid TEXT NOT NULL,
    actor_json TEXT NOT NULL, operation TEXT NOT NULL, previous_state_json TEXT NOT NULL,
    requested_change_json TEXT NOT NULL, expected_version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING', created_at TEXT NOT NULL,
    FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE RESTRICT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_document_sync_events_active
    ON document_sync_events(organization_id,document_id)
    WHERE status IN ('PENDING','RUNNING','SUSPENDED','CONFLICT');
CREATE TABLE IF NOT EXISTS document_sync_event_jobs (
    event_id INTEGER NOT NULL, job_id INTEGER NOT NULL UNIQUE,
    PRIMARY KEY(event_id,job_id), FOREIGN KEY(event_id) REFERENCES document_sync_events(id),
    FOREIGN KEY(job_id) REFERENCES sync_jobs(id)
);

CREATE TABLE IF NOT EXISTS document_patterns (
    id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id INTEGER NOT NULL,
    pattern_key TEXT NOT NULL, version INTEGER NOT NULL, definition_json TEXT NOT NULL,
    definition_sha256 TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('ACTIVE','INACTIVE')),
    published_by INTEGER, published_at TEXT NOT NULL,
    UNIQUE(organization_id,pattern_key,version)
);
CREATE TABLE IF NOT EXISTS document_pattern_bindings (
    pattern_id INTEGER PRIMARY KEY,
    organization_id INTEGER NOT NULL,
    bindings_json TEXT NOT NULL,
    FOREIGN KEY(pattern_id) REFERENCES document_patterns(id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_document_pattern_bindings_org
    ON document_pattern_bindings(organization_id, pattern_id);
CREATE TRIGGER IF NOT EXISTS document_pattern_bindings_no_update
    BEFORE UPDATE ON document_pattern_bindings
    BEGIN SELECT RAISE(ABORT, 'Published pattern bindings are immutable'); END;
CREATE TRIGGER IF NOT EXISTS document_pattern_bindings_no_delete
    BEFORE DELETE ON document_pattern_bindings
    BEGIN SELECT RAISE(ABORT, 'Published pattern bindings cannot be deleted'); END;
CREATE INDEX IF NOT EXISTS idx_document_patterns_active
    ON document_patterns(organization_id,status,pattern_key);
CREATE TABLE IF NOT EXISTS document_classifications (
    document_id INTEGER PRIMARY KEY, organization_id INTEGER NOT NULL,
    original_code TEXT NOT NULL, pattern_id INTEGER NOT NULL, pattern_version INTEGER NOT NULL,
    indices_json TEXT NOT NULL, metadata_json TEXT NOT NULL, index_origins_json TEXT NOT NULL,
    destination_folder_id INTEGER NOT NULL, created_by INTEGER, created_at TEXT NOT NULL,
    searchable_fields_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE RESTRICT,
    FOREIGN KEY(pattern_id) REFERENCES document_patterns(id) ON DELETE RESTRICT
);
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

CREATE TABLE IF NOT EXISTS user_preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    language TEXT NOT NULL DEFAULT 'pt_BR'
        CHECK (language IN ('pt_BR', 'en', 'es')),
    theme TEXT NOT NULL DEFAULT 'system'
        CHECK (theme IN ('system', 'smartfile', 'light', 'dark')),
    accent_color TEXT NOT NULL DEFAULT 'blue'
        CHECK (accent_color IN ('blue', 'green', 'violet'))
);
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY, organization_id INTEGER NOT NULL REFERENCES organizations(id),
    name TEXT NOT NULL COLLATE NOCASE, manager_user_id INTEGER,
    UNIQUE(organization_id, name), UNIQUE(id, organization_id),
    FOREIGN KEY(organization_id, manager_user_id)
        REFERENCES organization_members(organization_id, user_id)
);
CREATE TABLE IF NOT EXISTS department_members (
    organization_id INTEGER NOT NULL, department_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    PRIMARY KEY(organization_id, user_id),
    FOREIGN KEY(department_id, organization_id) REFERENCES departments(id, organization_id),
    FOREIGN KEY(organization_id, user_id) REFERENCES organization_members(organization_id, user_id)
);
CREATE TABLE IF NOT EXISTS studio_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organization_id INTEGER NOT NULL REFERENCES organizations(id),
    name TEXT NOT NULL COLLATE NOCASE,
    pattern_json TEXT NOT NULL,
    pattern_source TEXT,
    bindings_json TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision > 0),
    updated_at TEXT NOT NULL,
    updated_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    UNIQUE (organization_id, name)
);
