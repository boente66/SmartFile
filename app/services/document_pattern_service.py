"""Publicação imutável e interpretação organizacional de padrões documentais."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date, datetime, timezone

from app.services.audit_service import AuditService


class DocumentPatternService:
    FIELD_TYPES = {"text", "integer", "enum", "date"}

    def __init__(self, database, session_context=None, document_service=None):
        self.database = database
        self.context = session_context
        self.audit = AuditService(database, session_context)
        self.documents = document_service

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def _authorize(self, organization_id: int, *, publish=False):
        row = self.database.fetch_one("SELECT status FROM organizations WHERE id=?", (organization_id,))
        if not row or row["status"] != "ACTIVE":
            raise PermissionError("Organização indisponível.")
        if self.context is None:
            return None
        if not self.context.is_authenticated():
            raise PermissionError("Entre no SmartFile para continuar.")
        if not publish:
            self.context.require_organization_permission(organization_id, "document.view")
        else:
            member = next((m for m in self.context.memberships
                           if m.organization_id == organization_id
                           and m.user_id == self.context.current_user.id
                           and m.status == "ACTIVE"), None)
            if not self.context.is_system_admin() and (member is None or member.role not in {"OWNER", "ADMIN"}):
                raise PermissionError("Somente administradores da organização podem publicar padrões.")
        return self.context.current_user.id

    @classmethod
    def validate_definition(cls, definition):
        if not isinstance(definition, dict):
            raise ValueError("A definição do padrão deve ser um objeto JSON.")
        fields = definition.get("fields")
        if not isinstance(fields, list) or not fields or len(fields) > 40:
            raise ValueError("O padrão deve declarar de 1 a 40 campos.")
        if not isinstance(definition.get("folder_id"), int):
            raise ValueError("Informe o identificador da pasta de destino.")
        keys = set()
        for field in fields:
            if not isinstance(field, dict):
                raise ValueError("Campo documental inválido.")
            key, label, kind = field.get("key"), field.get("label"), field.get("type")
            if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,49}", key) or key in keys:
                raise ValueError("Chave de campo inválida ou repetida.")
            if not isinstance(label, str) or not label.strip() or len(label) > 100:
                raise ValueError("Cada campo deve ter um rótulo amigável.")
            if kind not in cls.FIELD_TYPES:
                raise ValueError("Tipo de campo não suportado.")
            if kind == "enum" and (not isinstance(field.get("values"), list) or not field["values"]):
                raise ValueError("Campos enum devem definir valores permitidos.")
            keys.add(key)
        indices = definition.get("indices")
        if indices is not None:
            if not isinstance(indices, list) or len(indices) > 100:
                raise ValueError("Lista de índices inválida.")
            links = {}
            for item in indices:
                if not isinstance(item, dict) or not isinstance(item.get("key"), str):
                    raise ValueError("Vínculo de índice inválido.")
                key = item["key"]
                if key in links:
                    raise ValueError("Chave de índice repetida.")
                if ("field" in item) == ("inherits" in item):
                    raise ValueError("Índice deve apontar para um campo ou herdar outro índice.")
                if "field" in item and item["field"] not in keys:
                    raise ValueError("Índice aponta para campo inexistente.")
                links[key] = item.get("inherits")
            for key, parent in links.items():
                if parent is not None and parent not in links:
                    raise ValueError("Índice herda vínculo inexistente.")
            for key in links:
                seen = set(); current = key
                while current is not None:
                    if current in seen:
                        raise ValueError("Ciclo detectado na herança de índices.")
                    seen.add(current); current = links[current]
        return fields

    @staticmethod
    def _may_overlap(left, right):
        if len(left) != len(right):
            return False
        for a, b in zip(left, right):
            if a["type"] == b["type"] == "enum":
                if not set(map(str, a["values"])) & set(map(str, b["values"])):
                    return False
            elif a["type"] == "enum" and b["type"] == "integer":
                if any(not str(v).isdigit() for v in a["values"]): return False
            elif b["type"] == "enum" and a["type"] == "integer":
                if any(not str(v).isdigit() for v in b["values"]): return False
            elif {a["type"], b["type"]} == {"date", "integer"}:
                return False
        return True

    def publish(self, organization_id: int, pattern_key: str, definition: dict):
        user_id = self._authorize(organization_id, publish=True)
        if not isinstance(pattern_key, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", pattern_key):
            raise ValueError("Identificador de padrão inválido.")
        fields = self.validate_definition(definition)
        folder = self.database.fetch_one("SELECT id FROM folders WHERE id=? AND organization_id=? AND status='ACTIVE'",
                                         (definition["folder_id"], organization_id))
        if not folder:
            raise ValueError("Pasta de destino indisponível.")
        canonical = json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        now = self._now()
        with self.database.transaction() as conn:
            active = conn.execute("SELECT id,pattern_key,definition_json FROM document_patterns WHERE organization_id=? AND status='ACTIVE'", (organization_id,)).fetchall()
            for row in active:
                existing = json.loads(row["definition_json"])
                if row["pattern_key"] != pattern_key and self._may_overlap(fields, existing["fields"]):
                    raise ValueError(f"Conflito detectado com outro padrão ativo ({row['pattern_key']}).")
            version = conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM document_patterns WHERE organization_id=? AND pattern_key=?", (organization_id, pattern_key)).fetchone()[0]
            conn.execute("UPDATE document_patterns SET status='INACTIVE' WHERE organization_id=? AND pattern_key=? AND status='ACTIVE'", (organization_id, pattern_key))
            cursor = conn.execute("INSERT INTO document_patterns(organization_id,pattern_key,version,definition_json,definition_sha256,status,published_by,published_at) VALUES (?,?,?,?,?,'ACTIVE',?,?)", (organization_id,pattern_key,version,canonical,digest,user_id,now))
            pattern_id = cursor.lastrowid
            self.audit.record("DOCUMENT_PATTERN_PUBLISHED", organization_id=organization_id,
                              user_id=user_id, target_type="document_pattern", target_id=pattern_id,
                              details={"pattern_key":pattern_key,"version":version,"sha256":digest})
        return {"id": pattern_id, "pattern_key": pattern_key, "version": version,
                "definition_sha256": digest, "published_at": now}

    def deactivate(self, organization_id: int, pattern_id: int):
        user_id = self._authorize(organization_id, publish=True)
        with self.database.transaction() as conn:
            row = conn.execute("UPDATE document_patterns SET status='INACTIVE' WHERE id=? AND organization_id=? AND status='ACTIVE' RETURNING id,pattern_key,version", (pattern_id,organization_id)).fetchone()
            if not row:
                raise ValueError("Padrão ativo não encontrado.")
            self.audit.record("DOCUMENT_PATTERN_DEACTIVATED", organization_id=organization_id,
                              user_id=user_id, target_type="document_pattern", target_id=pattern_id,
                              details={"pattern_key":row["pattern_key"],"version":row["version"]})
        return True

    def history(self, organization_id: int, pattern_key: str | None = None):
        self._authorize(organization_id)
        sql = "SELECT id,pattern_key,version,definition_json,definition_sha256,status,published_by,published_at FROM document_patterns WHERE organization_id=?"
        params = [organization_id]
        if pattern_key is not None:
            sql += " AND pattern_key=?"; params.append(pattern_key)
        sql += " ORDER BY pattern_key,version DESC"
        return [dict(row) | {"definition": json.loads(row["definition_json"])}
                for row in self.database.fetch_all(sql,params)]

    def list_drafts(self, organization_id: int):
        self._authorize(organization_id, publish=True)
        return [dict(row) for row in self.database.fetch_all(
            "SELECT id,name,revision,updated_at,updated_by_user_id FROM studio_drafts "
            "WHERE organization_id=? ORDER BY name COLLATE NOCASE", (organization_id,))]

    def get_draft(self, organization_id: int, draft_id: int):
        self._authorize(organization_id, publish=True)
        row = self.database.fetch_one(
            "SELECT id,name,pattern_json,bindings_json,revision,updated_at,updated_by_user_id "
            "FROM studio_drafts WHERE id=? AND organization_id=?", (draft_id, organization_id))
        if row is None:
            raise ValueError("Rascunho não encontrado nesta organização.")
        result = dict(row)
        result["definition"] = json.loads(result.pop("pattern_json"))
        result["bindings"] = json.loads(result.pop("bindings_json"))
        return result

    def save_draft(self, organization_id: int, name: str, definition: dict,
                   bindings: dict | None = None, *, draft_id: int | None = None,
                   expected_revision: int | None = None):
        user_id = self._authorize(organization_id, publish=True)
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_. -]{0,79}", name.strip()):
            raise ValueError("Informe um nome de rascunho válido (até 80 caracteres).")
        if not isinstance(definition, dict):
            raise ValueError("O rascunho deve conter um objeto JSON.")
        if bindings is not None and not isinstance(bindings, dict):
            raise ValueError("Os vínculos do rascunho são inválidos.")
        canonical = json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        binding_json = json.dumps(bindings or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        now = self._now()
        try:
            with self.database.transaction() as conn:
                if draft_id is None:
                    cursor = conn.execute(
                        "INSERT INTO studio_drafts(organization_id,name,pattern_json,bindings_json,revision,updated_at,updated_by_user_id) "
                        "VALUES (?,?,?,?,1,?,?)", (organization_id, name.strip(), canonical, binding_json, now, user_id))
                    draft_id = cursor.lastrowid
                    revision = 1
                else:
                    row = conn.execute(
                        "SELECT revision FROM studio_drafts WHERE id=? AND organization_id=?",
                        (draft_id, organization_id)).fetchone()
                    if row is None:
                        raise ValueError("Rascunho não encontrado nesta organização.")
                    if expected_revision is not None and row["revision"] != expected_revision:
                        raise RuntimeError("Este rascunho foi alterado em outra sessão. Recarregue antes de salvar.")
                    revision = row["revision"] + 1
                    conn.execute(
                        "UPDATE studio_drafts SET name=?,pattern_json=?,bindings_json=?,revision=?,updated_at=?,updated_by_user_id=? "
                        "WHERE id=? AND organization_id=?",
                        (name.strip(), canonical, binding_json, revision, now, user_id, draft_id, organization_id))
                self.audit.record("DOCUMENT_PATTERN_DRAFT_SAVED", organization_id=organization_id,
                                  user_id=user_id, target_type="studio_draft", target_id=draft_id,
                                  details={"name": name.strip(), "revision": revision})
        except sqlite3.IntegrityError as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise ValueError("Já existe um rascunho com esse identificador nesta organização.") from exc
            raise
        return {"id": draft_id, "name": name.strip(), "revision": revision, "updated_at": now}

    def validate_draft(self, organization_id: int, pattern_key: str, definition: dict):
        self._authorize(organization_id, publish=True)
        fields = self.validate_definition(definition)
        if not isinstance(pattern_key, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", pattern_key):
            raise ValueError("Identificador de padrão inválido.")
        folder = self.database.fetch_one(
            "SELECT id,name FROM folders WHERE id=? AND organization_id=? AND status='ACTIVE'",
            (definition["folder_id"], organization_id))
        if not folder:
            raise ValueError("Vincule uma pasta de destino ativa desta organização.")
        active = self.database.fetch_all(
            "SELECT pattern_key,definition_json FROM document_patterns WHERE organization_id=? AND status='ACTIVE'",
            (organization_id,))
        for row in active:
            if row["pattern_key"] != pattern_key and self._may_overlap(fields, json.loads(row["definition_json"])["fields"]):
                raise ValueError(f"Conflito detectado com outro padrão ativo ({row['pattern_key']}).")
        return {"folder_id": folder["id"], "folder_name": folder["name"],
                "fields": len(fields), "conflicts": 0}

    def preview_draft(self, organization_id: int, pattern_key: str, definition: dict, code: str):
        self._authorize(organization_id, publish=True)
        self.validate_definition(definition)
        if not isinstance(code, str) or not code or len(code) > 500:
            raise ValueError("Informe um código documental válido.")
        fields = definition["fields"]
        parts = code.split("_")
        if len(parts) != len(fields):
            raise ValueError("Quantidade de partes incompatível com o padrão.")
        values = {field["key"]: self._parse_field(value, field)
                  for value, field in zip(parts, fields)}
        active = self.database.fetch_all(
            "SELECT pattern_key,definition_json FROM document_patterns "
            "WHERE organization_id=? AND status='ACTIVE' AND pattern_key<>?",
            (organization_id, pattern_key))
        for row in active:
            other_fields = json.loads(row["definition_json"])["fields"]
            if len(other_fields) != len(parts):
                continue
            try:
                for value, field in zip(parts, other_fields):
                    self._parse_field(value, field)
            except ValueError:
                continue
            raise ValueError(f"Ensaio ambíguo: o código também corresponde ao padrão ativo {row['pattern_key']}.")
        dates = {field.get("date_role"): values[field["key"]]
                 for field in fields if field["type"] == "date" and field.get("date_role")}
        if dates.get("admission") and dates.get("termination") and dates["termination"] < dates["admission"]:
            raise ValueError("A data de demissão não pode ser anterior à data de admissão.")
        folder = self.database.fetch_one(
            "SELECT id,name FROM folders WHERE id=? AND organization_id=? AND status='ACTIVE'",
            (definition.get("folder_id"), organization_id))
        if folder is None:
            raise ValueError("Pasta de destino indisponível.")
        output = []
        metadata = {}
        for field in fields:
            value = values[field["key"]]
            shown = value
            if field["type"] == "date":
                shown = datetime.strptime(value, "%Y-%m-%d").strftime("%d/%m/%Y")
            elif field["type"] == "enum":
                shown = field.get("display_values", {}).get(str(value), value)
            output.append({"key": field["key"], "label": field["label"], "value": shown})
            metadata[field["key"]] = value
        index_specs = definition.get("indices")
        if index_specs is None:
            index_specs = [{"key": field["key"], "field": field["key"]}
                           for field in fields if field.get("index", True)]
        by_index = {item["key"]: item for item in index_specs}
        indices, origins = {}, {}
        def resolve_index(key):
            if key in indices:
                return indices[key]
            item = by_index[key]
            if "field" in item:
                indices[key], origins[key] = values[item["field"]], "DOCUMENT_CODE"
            else:
                indices[key], origins[key] = resolve_index(item["inherits"]), "INHERITED"
            return indices[key]
        for key in by_index:
            resolve_index(key)
        return {"organization_id": organization_id, "code": code, "pattern_id": None,
                "pattern_key": pattern_key, "pattern_version": None, "definition": definition,
                "indices": indices, "metadata": metadata, "index_origins": origins,
                "fields": output, "folder_id": folder["id"], "folder_name": folder["name"]}

    @staticmethod
    def _parse_field(value, field):
        kind = field["type"]
        if kind == "enum":
            allowed = list(map(str, field["values"]))
            if value not in allowed: raise ValueError("Código documental fora dos valores permitidos.")
            return value
        if kind == "integer":
            if not re.fullmatch(r"\d+", value): raise ValueError("Campo numérico inválido.")
            return int(value)
        if kind == "date":
            if not re.fullmatch(r"\d{8}", value): raise ValueError("Data inválida no código documental.")
            try: return date.strptime(value, "%d%m%Y").isoformat()
            except AttributeError:
                try: return datetime.strptime(value, "%d%m%Y").date().isoformat()
                except ValueError as exc: raise ValueError("Data inexistente no código documental.") from exc
        if not value or len(value) > int(field.get("max_length", 120)):
            raise ValueError("Campo textual vazio ou acima do limite.")
        return value

    def interpret(self, organization_id: int, code: str):
        self._authorize(organization_id)
        if self.context is not None:
            self.context.require_organization_permission(organization_id, "document.import")
        if not isinstance(code, str) or not code or len(code) > 500:
            raise ValueError("Informe um código documental válido.")
        rows = self.database.fetch_all("SELECT id,pattern_key,version,definition_json FROM document_patterns WHERE organization_id=? AND status='ACTIVE'", (organization_id,))
        matches = []
        parts = code.split("_")
        for row in rows:
            definition = json.loads(row["definition_json"]); fields = definition["fields"]
            if len(parts) != len(fields): continue
            try:
                values = {f["key"]: self._parse_field(v, f) for v, f in zip(parts, fields)}
            except ValueError: continue
            matches.append((row, definition, values))
        if not matches: raise ValueError("Código inválido ou padrão ativo não encontrado.")
        if len(matches) != 1: raise ValueError("Código ambíguo: mais de um padrão ativo corresponde.")
        row, definition, values = matches[0]
        dates = {f.get("date_role"): values[f["key"]] for f in definition["fields"] if f["type"] == "date" and f.get("date_role")}
        if dates.get("admission") and dates.get("termination") and dates["termination"] < dates["admission"]:
            raise ValueError("A data de demissão não pode ser anterior à data de admissão.")
        folder = self.database.fetch_one("SELECT id,name FROM folders WHERE id=? AND organization_id=? AND status='ACTIVE'", (definition["folder_id"],organization_id))
        if not folder: raise ValueError("Pasta de destino indisponível.")
        output = []
        indices = {}
        origins = {}
        metadata = {}
        for field in definition["fields"]:
            value = values[field["key"]]
            if field["type"] == "date": value = datetime.strptime(value,"%Y-%m-%d").strftime("%d/%m/%Y")
            elif field["type"] == "enum": value = field.get("display_values",{}).get(str(value),value)
            output.append({"key":field["key"],"label":field["label"],"value":value})
            metadata[field["key"]] = values[field["key"]]
        index_specs = definition.get("indices")
        if index_specs is None:
            index_specs = [{"key":field["key"],"field":field["key"]}
                           for field in definition["fields"] if field.get("index",True)]
        by_index = {item["key"]:item for item in index_specs}
        def resolve_index(key):
            if key in indices: return indices[key]
            item = by_index[key]
            if "field" in item:
                indices[key] = values[item["field"]]
                origins[key] = "DOCUMENT_CODE"
            else:
                indices[key] = resolve_index(item["inherits"])
                origins[key] = "INHERITED"
            return indices[key]
        for key in by_index: resolve_index(key)
        return {"organization_id":organization_id,"code":code,"pattern_id":row["id"],
                "pattern_key":row["pattern_key"],"pattern_version":row["version"],
                "definition":definition,"indices":indices,"metadata":metadata,
                "index_origins":origins,
                "fields":output,"folder_id":folder["id"],"folder_name":folder["name"]}

    def add_document(self, organization_id: int, code: str, file_path: str, *, sync_cloud=True,
                     source_type="IMPORT", cancelled=None):
        if self.documents is None: raise RuntimeError("Serviço documental indisponível.")
        interpretation = self.interpret(organization_id,code)
        self.documents._require("document.import",organization_id)
        definition = interpretation["definition"]
        # Revalidate the exact active immutable version immediately before persistence.
        active = self.database.fetch_one("SELECT status,version,definition_sha256 FROM document_patterns WHERE id=? AND organization_id=?",(interpretation["pattern_id"],organization_id))
        digest = hashlib.sha256(json.dumps(definition,ensure_ascii=False,sort_keys=True,separators=(",", ":")).encode()).hexdigest()
        if not active or active["status"] != "ACTIVE" or active["version"] != interpretation["pattern_version"] or active["definition_sha256"] != digest:
            raise ValueError("O padrão mudou; interprete o código novamente.")
        payload = {"original_code":code,"pattern_id":interpretation["pattern_id"],
                   "pattern_version":interpretation["pattern_version"],
                   "indices_json":json.dumps(interpretation["indices"],ensure_ascii=False,sort_keys=True),
                   "metadata_json":json.dumps(interpretation["metadata"],ensure_ascii=False,sort_keys=True),
                   "index_origins_json":json.dumps(interpretation["index_origins"],ensure_ascii=False,sort_keys=True)}
        title = next((str(interpretation["metadata"][f["key"]]) for f in definition["fields"] if f.get("name_field")),code)
        return self.documents.import_document(file_path,interpretation["folder_id"],organization_id=organization_id,
            title=title,source_type=source_type,sync_cloud=sync_cloud,cancelled=cancelled,classification=payload)
