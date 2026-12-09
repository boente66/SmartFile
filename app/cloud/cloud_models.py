from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class CloudProviderType(StrEnum):
    ONEDRIVE = "ONEDRIVE"
    GOOGLE_DRIVE = "GOOGLE_DRIVE"


class CloudOAuthState(StrEnum):
    NOT_CONFIGURED = "NOT_CONFIGURED"
    DISCONNECTED = "DISCONNECTED"
    AUTHENTICATING = "AUTHENTICATING"
    CONNECTED = "CONNECTED"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    REAUTH_REQUIRED = "REAUTH_REQUIRED"
    ERROR = "ERROR"
    DISABLED = "DISABLED"


class CloudConfigurationSource(StrEnum):
    BUNDLED = "BUNDLED"
    ENVIRONMENT = "ENVIRONMENT"
    ADMIN_LOCAL = "ADMIN_LOCAL"
    DEVELOPMENT = "DEVELOPMENT"
    MISSING = "MISSING"


class CloudSyncState(StrEnum):
    LOCAL_ONLY = "LOCAL_ONLY"
    PENDING_UPLOAD = "PENDING_UPLOAD"
    UPLOADING = "UPLOADING"
    SYNCED = "SYNCED"
    PENDING_DOWNLOAD = "PENDING_DOWNLOAD"
    CONFLICT = "CONFLICT"
    ERROR = "ERROR"
    SYNC_ERROR = "SYNC_ERROR"
    REMOTE_DELETED = "REMOTE_DELETED"
    LOCAL_DELETED = "LOCAL_DELETED"


class CloudStorageQuotaStatus(StrEnum):
    LOADING = "LOADING"
    AVAILABLE = "AVAILABLE"
    TEMPORARILY_UNAVAILABLE = "TEMPORARILY_UNAVAILABLE"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    NOT_SUPPORTED = "NOT_SUPPORTED"


class CloudJobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    RETRY = "RETRY"
    ERROR = "ERROR"


class CloudOperation(StrEnum):
    UPLOAD = "UPLOAD"
    DOWNLOAD = "DOWNLOAD"
    DELETE = "DELETE"
    RENAME = "RENAME"
    MOVE = "MOVE"
    SYNC = "SYNC"


class RemoteItemType(StrEnum):
    UNKNOWN = "UNKNOWN"
    FILE = "FILE"
    FOLDER = "FOLDER"


class CloudFolderManagementMode(StrEnum):
    MANAGED = "MANAGED"
    ADOPTED = "ADOPTED"


@dataclass(slots=True)
class CloudAccount:
    id: int | None = None
    organization_id: int = 0
    provider: str = ""
    email: str | None = None
    display_name: str | None = None
    access_token: str = ""
    refresh_token: str | None = None
    expires_at: str | None = None
    status: str = "ACTIVE"
    created_at: str = ""
    token_ref: str | None = None


@dataclass(slots=True)
class CloudSettings:
    organization_id: int
    cloud_account_id: int | None = None
    sync_mode: str = "LOCAL"
    remote_root_id: str | None = None
    last_sync: str | None = None
    delta_token: str | None = None
    paused: bool = False


@dataclass(slots=True)
class SyncJob:
    id: int | None = None
    document_id: int = 0
    operation: str = CloudOperation.UPLOAD
    provider: str = ""
    status: str = CloudJobStatus.PENDING
    attempts: int = 0
    last_error: str | None = None
    created_at: str = ""
    updated_at: str = ""
    organization_id: int | None = None
    cloud_account_id: int | None = None
    mount_id: int | None = None
    remote_id: str | None = None


@dataclass(frozen=True, slots=True)
class CloudAuthResult:
    access_token: str = ""
    refresh_token: str | None = None
    expires_at: datetime | None = None
    email: str | None = None
    display_name: str | None = None
    authorization_url: str | None = None
    code_verifier: str | None = None


@dataclass(frozen=True, slots=True)
class RemoteMetadata:
    remote_id: str
    name: str
    size: int = 0
    version: str | None = None
    modified_at: str | None = None
    parent_id: str | None = None
    deleted: bool = False
    item_type: RemoteItemType = RemoteItemType.UNKNOWN
    mime_type: str | None = None
    provider_hash: str | None = None


@dataclass(frozen=True, slots=True)
class CloudUploadRequest:
    local_path: Path
    remote_name: str
    remote_parent_id: str | None = None
    remote_id: str | None = None


@dataclass(frozen=True, slots=True)
class CloudStorageQuota:
    """Snapshot da capacidade informada pelo provedor remoto, sempre em bytes."""

    provider: str
    total_bytes: int | None = None
    used_bytes: int | None = None
    available_bytes: int | None = None
    fetched_at: datetime | None = None
    status: CloudStorageQuotaStatus = CloudStorageQuotaStatus.NOT_SUPPORTED
    provider_state: str | None = None
    message: str | None = None

    @property
    def percent(self) -> float | None:
        if self.total_bytes is None or self.used_bytes is None or self.total_bytes <= 0:
            return None
        return min(100.0, max(0.0, self.used_bytes * 100.0 / self.total_bytes))


@dataclass(slots=True)
class CloudFolderMapping:
    organization_id: int
    folder_id: int
    provider: str
    remote_id: str
    remote_parent_id: str | None
    remote_name: str
    synced_at: str
    cloud_account_id: int | None = None
    management_mode: CloudFolderManagementMode = CloudFolderManagementMode.MANAGED
