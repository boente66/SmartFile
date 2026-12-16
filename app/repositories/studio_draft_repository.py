from app.repositories.base_repository import BaseRepository


class StudioDraftRepository(BaseRepository):
    """Rascunhos isolados por organização; publicação não faz parte deste repositório."""

    def list(self, organization_id):
        return self._fetch_all(
            "SELECT id,name,revision,updated_at FROM studio_drafts WHERE organization_id=? ORDER BY name",
            (organization_id,),
        )

    def get(self, organization_id, draft_id):
        return self._fetch_one("SELECT * FROM studio_drafts WHERE organization_id=? AND id=?",
                               (organization_id, draft_id))

    def create(self, organization_id, name, pattern_json, bindings_json, user_id, now):
        return self._write(
            """INSERT INTO studio_drafts
               (organization_id,name,pattern_json,bindings_json,updated_by_user_id,updated_at)
               VALUES (?,?,?,?,?,?)""",
            (organization_id, name, pattern_json, bindings_json, user_id, now),
        ).lastrowid

    def update(self, organization_id, draft_id, revision, name, pattern_json, bindings_json, user_id, now):
        return self._write(
            """UPDATE studio_drafts SET name=?,pattern_json=?,bindings_json=?,
               updated_by_user_id=?,updated_at=?,revision=revision+1
               WHERE organization_id=? AND id=? AND revision=?""",
            (name, pattern_json, bindings_json, user_id, now, organization_id, draft_id, revision),
        ).rowcount == 1
