from __future__ import annotations

from uuid import uuid4

from app.entities.organization_entity import OrganizationEntity
from app.repositories.base_repository import BaseRepository


class OrganizationRepository(BaseRepository):
    def create(self, entity: OrganizationEntity) -> OrganizationEntity:
        entity.public_uuid = entity.public_uuid or str(uuid4())
        cursor = self._write(
            """
            INSERT INTO organizations (
                public_uuid, name, description, slug, icon, color, created_at, updated_at, archived_at,
                template_code, profile_code, storage_plan_code, is_default, status, usage_type
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (entity.public_uuid, *self._values(entity)),
        )
        entity.id = cursor.lastrowid
        return entity

    def update(self, entity: OrganizationEntity) -> OrganizationEntity:
        self._write(
            """
            UPDATE organizations SET name = ?, description = ?, slug = ?, icon = ?, color = ?,
                created_at = ?, updated_at = ?, archived_at = ?, template_code = ?,
                profile_code = ?, storage_plan_code = ?, is_default = ?, status = ?, usage_type = ? WHERE id = ?
            """,
            (*self._values(entity), entity.id),
        )
        return entity

    def delete(self, organization_id: int, updated_at: str) -> bool:
        return self._write(
            "UPDATE organizations SET status = 'DELETED', updated_at = ? WHERE id = ? AND is_default = 0",
            (updated_at, organization_id),
        ).rowcount > 0

    def archive(self, organization_id: int, archived_at: str) -> bool:
        return self._write(
            "UPDATE organizations SET status='DELETED', archived_at=?, updated_at=? WHERE id=? AND status='ACTIVE'",
            (archived_at, archived_at, organization_id),
        ).rowcount > 0

    def restore(self, organization_id: int, updated_at: str) -> bool:
        return self._write(
            "UPDATE organizations SET status='ACTIVE', archived_at=NULL, updated_at=? WHERE id=? AND archived_at IS NOT NULL",
            (updated_at, organization_id),
        ).rowcount > 0

    def find_by_id(self, organization_id: int) -> OrganizationEntity | None:
        row = self._fetch_one("SELECT * FROM organizations WHERE id = ?", (organization_id,))
        return self._entity(row) if row else None

    def find_by_slug(self, slug: str) -> OrganizationEntity | None:
        row = self._fetch_one("SELECT * FROM organizations WHERE slug = ?", (slug,))
        return self._entity(row) if row else None

    def find_all(self) -> list[OrganizationEntity]:
        return [
            self._entity(row)
            for row in self._fetch_all(
                "SELECT * FROM organizations WHERE status = 'ACTIVE' ORDER BY is_default DESC, name"
            )
        ]

    def find_archived(self) -> list[OrganizationEntity]:
        return [self._entity(row) for row in self._fetch_all(
            "SELECT * FROM organizations WHERE archived_at IS NOT NULL ORDER BY archived_at DESC"
        )]

    def count_documents(self, organization_id: int) -> int:
        return int(self._fetch_one("SELECT COUNT(*) total FROM documents WHERE organization_id=? AND status!='DELETED'", (organization_id,))["total"])

    def count_folders(self, organization_id: int) -> int:
        return int(self._fetch_one("SELECT COUNT(*) total FROM folders WHERE organization_id=? AND status='ACTIVE'", (organization_id,))["total"])

    def cloud_summary(self, organization_id: int):
        return self._fetch_one(
            "SELECT sync_mode,last_sync FROM cloud_settings WHERE organization_id=?",
            (organization_id,),
        )

    def has_sync_in_progress(self, organization_id: int) -> bool:
        return self._fetch_one(
            """SELECT 1 FROM sync_jobs
            JOIN documents ON documents.id=sync_jobs.document_id
            WHERE documents.organization_id=? AND sync_jobs.status IN
            ('PENDING','PENDING_UPLOAD','PENDING_DOWNLOAD','RUNNING','UPLOADING') LIMIT 1""",
            (organization_id,),
        ) is not None

    def find_default(self) -> OrganizationEntity | None:
        row = self._fetch_one(
            """
            SELECT * FROM organizations WHERE status = 'ACTIVE'
            ORDER BY is_default DESC, id LIMIT 1
            """
        )
        return self._entity(row) if row else None

    def get_active_id(self) -> int | None:
        row = self._fetch_one(
            "SELECT value FROM app_settings WHERE key = 'active_organization_id'"
        )
        try:
            return int(row["value"]) if row else None
        except (TypeError, ValueError):
            return None

    def set_active_id(self, organization_id: int) -> None:
        self._write(
            """
            INSERT INTO app_settings (key, value) VALUES ('active_organization_id', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (str(organization_id),),
        )

    def set_storage_profile(self, organization_id: int, template_code: str, plan_code: str, updated_at: str) -> None:
        self._write(
            "UPDATE organizations SET template_code=?, storage_plan_code=?, updated_at=? WHERE id=?",
            (template_code.upper(), plan_code.upper(), updated_at, organization_id),
        )

    def set_feature_profile(self, organization_id: int, profile_code: str, updated_at: str) -> None:
        self._write(
            "UPDATE organizations SET profile_code=?, updated_at=? WHERE id=?",
            (profile_code.upper(), updated_at, organization_id),
        )

    @staticmethod
    def _values(entity: OrganizationEntity) -> tuple[object, ...]:
        return (
            entity.name, entity.description, entity.slug, entity.icon, entity.color,
            entity.created_at, entity.updated_at, entity.archived_at, entity.template_code,
            entity.profile_code, entity.storage_plan_code, int(entity.is_default), entity.status, entity.usage_type,
        )

    @staticmethod
    def _entity(row) -> OrganizationEntity:
        return OrganizationEntity(
            public_uuid=row["public_uuid"],
            id=row["id"], name=row["name"], description=row["description"],
            slug=row["slug"], icon=row["icon"], color=row["color"],
            created_at=row["created_at"], updated_at=row["updated_at"],
            archived_at=row["archived_at"] if "archived_at" in row.keys() else None,
            template_code=row["template_code"] if "template_code" in row.keys() else "EMPTY",
            profile_code=(
                row["profile_code"] if "profile_code" in row.keys()
                else row["template_code"] if "template_code" in row.keys() else "EMPTY"
            ),
            storage_plan_code=row["storage_plan_code"] if "storage_plan_code" in row.keys() else "PERSONAL_10GB",
            usage_type=row["usage_type"] if "usage_type" in row.keys() else "INDIVIDUAL",
            is_default=bool(row["is_default"]), status=row["status"],
        )
