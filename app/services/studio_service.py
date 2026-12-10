"""Fronteira administrativa do Studio: rascunhos e ensaios, sem publicação."""
import json
from datetime import datetime, timezone

from app.auth.session_context import ROLE_PERMISSIONS
from app.repositories.folder_repository import FolderRepository
from app.repositories.studio_draft_repository import StudioDraftRepository
from app.services.audit_service import AuditService
from app.services.document_pattern_engine import DocumentPattern, FolderBinding, PatternError, MAX_JSON
from app.services.organization_feature_service import OrganizationFeatureService


class StudioService:
    def __init__(self, database, context, organization_id):
        self.database, self.context, self.organization_id = database, context, organization_id
        self.session_id = context.session_id
        self.user_id = getattr(context.current_user, "id", None)
        self.repository = StudioDraftRepository(database=database)
        self.folder_repository = FolderRepository(database=database)
        self.audit = AuditService(database, context)
        self.features = OrganizationFeatureService(database, context)

    def require(self, permission):
        ctx, oid = self.context, self.organization_id
        if (not ctx.is_authenticated() or ctx.session_id != self.session_id
                or getattr(ctx.current_user, "id", None) != self.user_id
                or getattr(ctx.active_organization, "id", None) != oid):
            raise PermissionError("Sessão ou organização do Studio mudou. Abra novamente.")
        ctx.require_organization_permission(oid, permission)
        # Reconsulta associação: uma janela aberta não perpetua um papel revogado.
        row = self.database.fetch_one(
            "SELECT role,status FROM organization_members WHERE organization_id=? AND user_id=?",
            (oid, self.user_id),
        )
        if not row or row["status"] != "ACTIVE":
            raise PermissionError("Vínculo organizacional não está ativo.")
        permissions = ROLE_PERMISSIONS.get(row["role"], set())
        if not (ctx.is_system_admin() or "*" in permissions or permission in permissions):
            raise PermissionError("Permissão do Studio revogada.")
        if (getattr(ctx.active_organization, "usage_type", "INDIVIDUAL") != "ORGANIZATION"
                or not self.features.for_organization(ctx.active_organization).has("access_control")):
            raise PermissionError("Studio indisponível neste espaço.")

    def folders(self):
        self.require("studio.view")
        return self.folder_repository.find_all(self.organization_id)

    def list_drafts(self):
        self.require("studio.view")
        return [dict(row) for row in self.repository.list(self.organization_id)]

    def load(self, draft_id):
        self.require("studio.view")
        row = self.repository.get(self.organization_id, draft_id)
        if row is None:
            raise ValueError("Rascunho não encontrado nesta organização.")
        result = dict(row)
        result["bindings"] = json.loads(result.pop("bindings_json"))
        return result

    @staticmethod
    def _validate_source(source):
        if not isinstance(source, str) or len(source) > MAX_JSON:
            raise PatternError("Texto JSON acima do limite ou inválido.")

    def _snapshot(self, bindings):
        """Deriva pais da árvore real, nunca aceita pai/organização fornecido pelo editor."""
        if not isinstance(bindings, dict) or len(bindings) > 10000:
            raise PatternError("Vínculos inválidos.")
        folders = {str(folder.id): folder for folder in self.folder_repository.find_all(self.organization_id)}
        included = {}
        for fid, row in bindings.items():
            if not isinstance(fid, str) or fid not in folders:
                raise PatternError("Pasta vinculada não existe ou não está ativa nesta organização.")
            if (not isinstance(row, dict) or set(row) != {"indexes", "destination", "inherit"}
                    or type(row["destination"]) is not bool or type(row["inherit"]) is not bool
                    or not isinstance(row["indexes"], dict) or len(row["indexes"]) > 64
                    or any(not isinstance(k, str) or len(k) > 64 or type(v) not in (str, int, bool)
                           or (isinstance(v, str) and len(v) > 4096)
                           or (type(v) is int and v.bit_length() > 220)
                           for k, v in row["indexes"].items())):
                raise PatternError("Propriedades de vínculo inválidas.")
            cursor, seen = fid, set()
            while cursor is not None:
                if cursor in seen or len(seen) >= 128 or cursor not in folders:
                    raise PatternError("Hierarquia inválida ou fora da organização.")
                seen.add(cursor)
                entity = folders[cursor]
                parent = str(entity.parent_id) if entity.parent_id is not None else None
                included[cursor] = (entity, parent)
                cursor = parent
                if len(included) > 10000:
                    raise PatternError("Limite de pastas vinculadas excedido.")
        encoded = json.dumps(bindings, ensure_ascii=False, allow_nan=False)
        if len(encoded) > 1024 * 1024:
            raise PatternError("Configuração de vínculos acima do limite.")
        snapshot = []
        for fid, (_, parent) in included.items():
            row = bindings.get(fid, {"indexes": {}, "destination": False, "inherit": True})
            snapshot.append(FolderBinding(fid, parent, row["indexes"], row["destination"], row["inherit"]))
        return encoded, snapshot

    def save(self, name, source, bindings, *, draft_id=None, revision=None):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            raise ValueError("Informe o nome do rascunho (até 100 caracteres).")
        self._validate_source(source)
        with self.database.transaction():
            self.require("studio.edit")
            encoded, _ = self._snapshot(bindings)
            now = datetime.now(timezone.utc).isoformat()
            if draft_id is None:
                draft_id = self.repository.create(self.organization_id, name.strip(), source, encoded,
                                                  self.user_id, now)
            elif not self.repository.update(self.organization_id, draft_id, revision, name.strip(),
                                            source, encoded, self.user_id, now):
                raise ValueError("Rascunho desatualizado ou indisponível. Reabra antes de salvar.")
            self.audit.record("STUDIO_DRAFT_SAVED", organization_id=self.organization_id,
                              target_type="studio_draft", target_id=draft_id,
                              description="Rascunho documental salvo.")
            return self.load(draft_id)

    def validate(self, source, bindings):
        self.require("studio.test")
        pattern = DocumentPattern(source)
        _, snapshot = self._snapshot(bindings)
        return pattern.resolve_bindings(snapshot)

    def inspect(self, source, bindings, folder_id):
        self.require("studio.test")
        pattern = DocumentPattern(source)
        augmented = dict(bindings)
        augmented.setdefault(folder_id, {"indexes": {}, "destination": False, "inherit": True})
        _, snapshot = self._snapshot(augmented)
        return pattern.effective_indexes(snapshot, folder_id)

    def simulate(self, source, bindings, code):
        self.require("studio.test")
        pattern = DocumentPattern(source)
        _, snapshot = self._snapshot(bindings)
        return pattern.classify(code, snapshot)
