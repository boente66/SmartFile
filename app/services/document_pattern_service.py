"""Publicação imutável e interpretação organizacional de padrões documentais."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal

from app.services.audit_service import AuditService
from app.services.document_pattern_engine import DocumentPattern, FolderBinding, PatternError, MAX_JSON, MAX_CODE
from app.utils.jsonc import loads_jsonc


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

    @staticmethod
    def _definition_object(definition):
        if isinstance(definition, str):
            if len(definition) > MAX_JSON:
                raise ValueError("Texto da definição acima do limite de 65536 caracteres.")
            parsed = loads_jsonc(definition)
            if not isinstance(parsed, dict):
                raise ValueError("A definição do padrão deve ser um objeto JSON.")
            return parsed
        if isinstance(definition, dict):
            return definition
        raise ValueError("A definição do padrão deve ser texto JSONC ou objeto JSON.")

    @staticmethod
    def _engine_definition(definition, pattern_key, version=1):
        """Adapt published beta.10 JSON to the original, canonical engine.

        The persisted JSON is deliberately left untouched for immutable history
        and rollback. Only interpretation uses this in-memory adapter.
        """
        definition = DocumentPatternService._definition_object(definition)
        if (definition.get("schema_version") == 2
                or {"name", "version", "separator", "fields", "classification"} <= definition.keys()):
            source = definition
        else:
            fields = definition.get("fields")
            if not isinstance(fields, list):
                raise ValueError("O padrão deve declarar campos documentais.")
            converted = []
            date_roles = {}
            for field in fields:
                if not isinstance(field, dict):
                    raise ValueError("Campo documental inválido.")
                kind = field.get("type")
                engine_kind = {"text": "string", "integer": "int", "enum": "string", "date": "date"}.get(kind)
                if engine_kind is None:
                    raise ValueError("Tipo de campo não suportado.")
                item = {"name": field["key"], "type": engine_kind}
                if kind == "date":
                    item["format"] = "ddMMyyyy"
                    if field.get("date_role"):
                        date_roles[field["date_role"]] = field["key"]
                if kind == "enum":
                    item["allowed_values"] = field["values"]
                if kind == "text":
                    item["max_length"] = field.get("max_length", 120)
                converted.append(item)
            rules = []
            if "admission" in date_roles and "termination" in date_roles:
                rules.append({"left": date_roles["termination"], "operator": ">=",
                              "right": date_roles["admission"],
                              "message": "A data de demissão não pode ser anterior à data de admissão."})
            source = {"name": str(pattern_key), "version": int(version), "separator": "_",
                      "fields": converted, "classification": [field["name"] for field in converted]}
            if isinstance(definition.get("presentation"), dict):
                source["presentation"] = definition["presentation"]
            if isinstance(definition.get("naming"), dict):
                source["naming"] = definition["naming"]
            if rules:
                source["validation"] = rules
        return DocumentPattern(json.dumps(source, ensure_ascii=False, allow_nan=False))

    @staticmethod
    def _json_value(value):
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        if isinstance(value, Decimal):
            return str(value)
        return value

    @classmethod
    def _display_fields(cls, definition, values):
        output, metadata = [], {}
        presentation = definition.get("presentation", {})
        configured = presentation.get("fields", {}) if isinstance(presentation, dict) else {}
        for field in definition["fields"]:
            key = field.get("key", field.get("name"))
            raw = values[key]
            metadata[key] = cls._json_value(raw)
            shown = raw
            if field.get("type") == "date" and isinstance(raw, (date, datetime)):
                shown = raw.strftime("%d/%m/%Y")
            elif field.get("type") == "enum":
                shown = configured.get(key, {}).get("value_labels", {}).get(
                    str(raw), field.get("display_values", {}).get(str(raw), raw))
            config = configured.get(key, {})
            if config.get("visible", True):
                output.append({"key": key, "label": config.get("label", field.get("label", key)),
                               "value": shown, "help_text": config.get("help_text", "")})
        return output, metadata

    @staticmethod
    def _uses_original_contract(definition):
        return isinstance(definition, dict) and (definition.get("schema_version") == 2 or {
            "name", "version", "separator", "fields", "classification"
        } <= definition.keys())

    def _binding_snapshot(self, organization_id, pattern, bindings):
        """Validate editor bindings against real organization folders and freeze them."""
        if not isinstance(bindings, dict) or len(bindings) > 10000:
            raise ValueError("Configure índices e destinos nas pastas da organização.")
        rows = self.database.fetch_all(
            "SELECT id,parent_id FROM folders WHERE organization_id=? AND status='ACTIVE'",
            (organization_id,),
        )
        known = {str(row["id"]): row for row in rows}
        normalized = {}
        for fid, config in bindings.items():
            if (not isinstance(fid, str) or fid not in known or not isinstance(config, dict)
                    or set(config) != {"indexes", "destination", "inherit"}
                    or not isinstance(config["indexes"], dict)
                    or len(config["indexes"]) > 64
                    or any(not isinstance(key, str) or len(key) > 64
                           or type(value) not in (str, int, bool)
                           or (isinstance(value, str) and len(value) > 4096)
                           or (type(value) is int and value.bit_length() > 220)
                           for key, value in config["indexes"].items())
                    or type(config["destination"]) is not bool
                    or type(config["inherit"]) is not bool):
                raise ValueError("Vínculo de pasta ausente ou fora desta organização.")
            normalized[fid] = config
        snapshot = []
        for fid, row in known.items():
            config = normalized.get(fid, {"indexes": {}, "destination": False, "inherit": True})
            parent = str(row["parent_id"]) if row["parent_id"] is not None else None
            snapshot.append(FolderBinding(fid, parent, config["indexes"],
                                          config["destination"], config["inherit"]))
        if len(json.dumps(bindings, ensure_ascii=False, allow_nan=False)) > 1024 * 1024:
            raise ValueError("Configuração de vínculos acima do limite.")
        pattern.resolve_bindings(snapshot)
        return snapshot

    @staticmethod
    def _bindings_for(pattern_id, organization_id, database):
        row = database.fetch_one(
            "SELECT bindings_json FROM document_pattern_bindings WHERE pattern_id=? AND organization_id=?",
            (pattern_id, organization_id),
        )
        if row is None:
            raise ValueError("Vínculos publicados indisponíveis para este padrão.")
        return [FolderBinding(**item) for item in json.loads(row["bindings_json"])]

    def _authorize(self, organization_id: int, *, publish=False):
        if type(organization_id) is not int or organization_id <= 0:
            raise PermissionError("Organização inválida.")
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
            member = next((item for item in self.context.memberships
                           if item.organization_id == organization_id
                           and item.user_id == self.context.current_user.id
                           and item.status == "ACTIVE"), None)
            if not self.context.is_system_admin() and (member is None or member.role not in {"OWNER", "ADMIN"}):
                raise PermissionError("Somente administradores da organização podem administrar padrões documentais.")
            self.context.require_organization_permission(organization_id, "studio.edit")
        return self.context.current_user.id

    @classmethod
    def validate_definition(cls, definition):
        definition = cls._definition_object(definition)
        if "schema_version" in definition and (
                type(definition["schema_version"]) is not int
                or definition["schema_version"] not in (1, 2)):
            raise ValueError("schema_version não suportado; use 1 ou 2.")
        if definition.get("schema_version") == 2:
            DocumentPattern(json.dumps(definition, ensure_ascii=False, allow_nan=False))
            return definition["fields"]
        if not isinstance(definition, dict):
            raise ValueError("A definição do padrão deve ser um objeto JSON.")
        if cls._uses_original_contract(definition):
            DocumentPattern(json.dumps(definition, ensure_ascii=False, allow_nan=False))
            return definition["fields"]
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
        cls._engine_definition(definition, "validation")
        return fields

    @staticmethod
    def _may_overlap(left, right):
        if len(left) != len(right):
            return False
        for a, b in zip(left, right):
            if not DocumentPatternService._components_overlap(a, b):
                return False
        return True

    @staticmethod
    def _wire_type(field):
        kind = field.get("type")
        return {"text": "string", "integer": "int", "enum": "string"}.get(kind, kind)

    @classmethod
    def _components_overlap(cls, left, right):
        lt, rt = cls._wire_type(left), cls._wire_type(right)
        lv = left.get("allowed_values", left.get("values"))
        rv = right.get("allowed_values", right.get("values"))
        if lt == "classification" or rt == "classification":
            if lt == rt == "classification":
                lfields, rfields = left["fields"], right["fields"]
                return len(lfields) == len(rfields) and all(
                    cls._components_overlap(a, b) for a, b in zip(lfields, rfields))
            other, values = (right, lv) if lt == "classification" else (left, rv)
            if cls._wire_type(other) != "string":
                return False
            if values is None:
                return True
            return any(isinstance(value, str) and value.startswith("[") and value.endswith("]")
                       for value in values)
        if lv is not None and rv is not None:
            return bool(set(map(str, lv)) & set(map(str, rv)))
        if lv is not None or rv is not None:
            values, other_type = (lv, rt) if lv is not None else (rv, lt)
            if other_type == "string":
                return bool(values)
            if other_type == "bool":
                return any(str(value) in {"true", "false"} for value in values)
            if other_type == "int":
                return any(re.fullmatch(r"[+-]?[0-9]{1,64}", str(value)) for value in values)
            if other_type == "decimal":
                return any(re.fullmatch(r"[+-]?[0-9]{1,64}(?:\.[0-9]{1,64})?", str(value))
                           for value in values)
            if other_type == "date":
                return any(isinstance(value, str) for value in values)
            return False
        if "string" in (lt, rt):
            return True
        if lt == rt:
            return True
        if {lt, rt} == {"int", "decimal"}:
            return True
        if {lt, rt} == {"int", "date"}:
            date_field = left if lt == "date" else right
            return date_field.get("format", "ddMMyyyy") in {"ddMMyyyy", "yyyyMMdd"}
        if {lt, rt} == {"decimal", "date"}:
            date_field = left if lt == "date" else right
            return date_field.get("format", "ddMMyyyy") in {"ddMMyyyy", "yyyyMMdd"}
        return False

    @classmethod
    def _definition_parts(cls, definition):
        if definition.get("schema_version") == 2:
            fields = {field["key"]: field for field in definition["fields"]}
            return [({"type": "classification", "fields": [fields[key] for key in definition["classification"]]}
                     if part == "classification" else fields[part])
                    for part in definition["code_definition"]["parts"]]
        if cls._uses_original_contract(definition):
            return definition["fields"]
        return definition["fields"]

    @classmethod
    def _definitions_may_overlap(cls, left, right):
        return cls._may_overlap(cls._definition_parts(left), cls._definition_parts(right))

    def publish(self, organization_id: int, pattern_key: str, definition: dict,
                *, bindings: dict | None = None):
        user_id = self._authorize(organization_id, publish=True)
        definition = self._definition_object(definition)
        if not isinstance(pattern_key, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", pattern_key):
            raise ValueError("Identificador de padrão inválido.")
        fields = self.validate_definition(definition)
        original_contract = self._uses_original_contract(definition)
        frozen_bindings = None
        if original_contract:
            engine = DocumentPattern(json.dumps(definition, ensure_ascii=False, allow_nan=False))
            frozen_bindings = self._binding_snapshot(organization_id, engine, bindings)
        else:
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
                if (row["pattern_key"] != pattern_key
                        and self._definitions_may_overlap(definition, existing)):
                    raise ValueError(f"Conflito detectado com outro padrão ativo ({row['pattern_key']}).")
            version = conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM document_patterns WHERE organization_id=? AND pattern_key=?", (organization_id, pattern_key)).fetchone()[0]
            conn.execute("UPDATE document_patterns SET status='INACTIVE' WHERE organization_id=? AND pattern_key=? AND status='ACTIVE'", (organization_id, pattern_key))
            cursor = conn.execute("INSERT INTO document_patterns(organization_id,pattern_key,version,definition_json,definition_sha256,status,published_by,published_at) VALUES (?,?,?,?,?,'ACTIVE',?,?)", (organization_id,pattern_key,version,canonical,digest,user_id,now))
            pattern_id = cursor.lastrowid
            if frozen_bindings is not None:
                frozen = json.dumps([binding.__dict__ for binding in frozen_bindings],
                                    ensure_ascii=False, sort_keys=True, allow_nan=False)
                conn.execute("INSERT INTO document_pattern_bindings(pattern_id,organization_id,bindings_json) VALUES (?,?,?)",
                             (pattern_id, organization_id, frozen))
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

    def active_patterns(self, organization_id: int):
        """Return active definitions only to members permitted to add documents."""
        self._authorize(organization_id)
        if self.context is not None:
            self.context.require_organization_permission(organization_id, "document.import")
        rows = self.database.fetch_all(
            """SELECT id,pattern_key,version,definition_json FROM document_patterns
               WHERE organization_id=? AND status='ACTIVE' ORDER BY pattern_key,version DESC""",
            (organization_id,),
        )
        return [dict(row) | {"definition": json.loads(row["definition_json"])} for row in rows]

    def document_presentation(self, organization_id: int, document_id: int):
        """Return visible, friendly field values from a document's immutable snapshot."""
        self._authorize(organization_id)
        row = self.database.fetch_one(
            """SELECT c.metadata_json,c.original_code,p.definition_json
               FROM document_classifications c JOIN document_patterns p
                 ON p.id=c.pattern_id AND p.organization_id=c.organization_id
               JOIN documents d ON d.id=c.document_id AND d.organization_id=c.organization_id
               WHERE c.organization_id=? AND c.document_id=?""",
            (organization_id, document_id),
        )
        if row is None:
            return []
        metadata = json.loads(row["metadata_json"])
        definition = json.loads(row["definition_json"])
        presentation = definition.get("presentation", {})
        configured = presentation.get("fields", {})
        result = []
        for field in definition.get("fields", []):
            key = field.get("key", field.get("name"))
            config = configured.get(key, {})
            if key not in metadata or config.get("visible", True) is False:
                continue
            value = metadata[key]
            if field.get("type") == "date" and isinstance(value, str):
                try:
                    value = date.fromisoformat(value).strftime("%d/%m/%Y")
                except ValueError:
                    pass
            if field.get("type") == "enum" or "allowed_values" in field:
                value = config.get("value_labels", field.get("display_values", {})).get(str(value), value)
            label = config.get("label", field.get("label", key))
            result.append({"key": key, "label": label, "value": value})
        return result

    def list_drafts(self, organization_id: int):
        self._authorize(organization_id, publish=True)
        return [dict(row) for row in self.database.fetch_all(
            "SELECT id,name,revision,updated_at,updated_by_user_id FROM studio_drafts "
            "WHERE organization_id=? ORDER BY name COLLATE NOCASE", (organization_id,))]

    def get_draft(self, organization_id: int, draft_id: int):
        self._authorize(organization_id, publish=True)
        row = self.database.fetch_one(
            "SELECT id,name,pattern_json,pattern_source,bindings_json,revision,updated_at,updated_by_user_id "
            "FROM studio_drafts WHERE id=? AND organization_id=?", (draft_id, organization_id))
        if row is None:
            raise ValueError("Rascunho não encontrado nesta organização.")
        result = dict(row)
        source = result.get("pattern_source") or result["pattern_json"]
        result["pattern_source"] = source
        result["definition"] = loads_jsonc(source)
        result.pop("pattern_json", None)
        result["bindings"] = json.loads(result.pop("bindings_json"))
        return result

    def save_draft(self, organization_id: int, name: str, definition: dict,
                   bindings: dict | None = None, *, draft_id: int | None = None,
                   expected_revision: int | None = None):
        user_id = self._authorize(organization_id, publish=True)
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_. -]{0,79}", name.strip()):
            raise ValueError("Informe um nome de rascunho válido (até 80 caracteres).")
        if isinstance(definition, str):
            self._definition_object(definition)
            source_to_store = definition
        elif isinstance(definition, dict):
            try:
                source_to_store = json.dumps(definition, ensure_ascii=False, separators=(",", ":"),
                                             allow_nan=False)
            except (ValueError, TypeError, RecursionError) as exc:
                raise ValueError("O rascunho contém valores JSON inválidos.") from exc
        else:
            raise ValueError("O rascunho deve conter texto JSONC ou objeto JSON.")
        if len(source_to_store) > MAX_JSON:
            raise ValueError("Texto da definição acima do limite de 65536 caracteres.")
        if bindings is not None and not isinstance(bindings, dict):
            raise ValueError("Os vínculos do rascunho são inválidos.")
        source = source_to_store
        definition_value = self._definition_object(source_to_store)
        canonical = json.dumps(definition_value, ensure_ascii=False, sort_keys=True,
                               separators=(",", ":"), allow_nan=False)
        binding_json = json.dumps(bindings or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        now = self._now()
        try:
            with self.database.transaction() as conn:
                if draft_id is None:
                    cursor = conn.execute(
                        "INSERT INTO studio_drafts(organization_id,name,pattern_json,pattern_source,bindings_json,revision,updated_at,updated_by_user_id) "
                        "VALUES (?,?,?,?,?,1,?,?)", (organization_id, name.strip(), canonical, source, binding_json, now, user_id))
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
                        "UPDATE studio_drafts SET name=?,pattern_json=?,pattern_source=?,bindings_json=?,revision=?,updated_at=?,updated_by_user_id=? "
                        "WHERE id=? AND organization_id=?",
                        (name.strip(), canonical, source, binding_json, revision, now, user_id, draft_id, organization_id))
                self.audit.record("DOCUMENT_PATTERN_DRAFT_SAVED", organization_id=organization_id,
                                  user_id=user_id, target_type="studio_draft", target_id=draft_id,
                                  details={"name": name.strip(), "revision": revision})
        except sqlite3.IntegrityError as exc:
            if "UNIQUE constraint failed" in str(exc):
                raise ValueError("Já existe um rascunho com esse identificador nesta organização.") from exc
            raise
        return {"id": draft_id, "name": name.strip(), "revision": revision, "updated_at": now}

    def validate_draft(self, organization_id: int, pattern_key: str, definition: dict,
                       bindings: dict | None = None):
        self._authorize(organization_id, publish=True)
        definition = self._definition_object(definition)
        fields = self.validate_definition(definition)
        if not isinstance(pattern_key, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", pattern_key):
            raise ValueError("Identificador de padrão inválido.")
        if self._uses_original_contract(definition):
            engine = DocumentPattern(json.dumps(definition, ensure_ascii=False, allow_nan=False))
            resolved = engine.resolve_bindings(self._binding_snapshot(organization_id, engine, bindings))
            if not resolved:
                raise ValueError("Configure ao menos uma pasta como destino de classificação.")
            return {"folder_id": None, "folder_name": f"{len(resolved)} destinos configurados",
                    "fields": len(fields), "conflicts": 0, "destinations": len(resolved)}
        folder = self.database.fetch_one(
            "SELECT id,name FROM folders WHERE id=? AND organization_id=? AND status='ACTIVE'",
            (definition["folder_id"], organization_id))
        if not folder:
            raise ValueError("Vincule uma pasta de destino ativa desta organização.")
        active = self.database.fetch_all(
            "SELECT pattern_key,definition_json FROM document_patterns WHERE organization_id=? AND status='ACTIVE'",
            (organization_id,))
        for row in active:
            if (row["pattern_key"] != pattern_key
                    and self._definitions_may_overlap(definition, json.loads(row["definition_json"]))):
                raise ValueError(f"Conflito detectado com outro padrão ativo ({row['pattern_key']}).")
        return {"folder_id": folder["id"], "folder_name": folder["name"],
                "fields": len(fields), "conflicts": 0}

    def preview_draft(self, organization_id: int, pattern_key: str, definition: dict,
                      code: str, bindings: dict | None = None):
        self._authorize(organization_id, publish=True)
        definition = self._definition_object(definition)
        self.validate_definition(definition)
        if not isinstance(code, str) or not code or len(code) > MAX_CODE:
            raise ValueError("Informe um código documental válido.")
        fields = definition["fields"]
        engine = self._engine_definition(definition, pattern_key)
        from PyQt6.QtCore import QCoreApplication
        from app.i18n.translator import language_manager
        active_locale = language_manager().language if QCoreApplication.instance() else "pt_BR"
        if self._uses_original_contract(definition):
            classified = engine.classify(code, self._binding_snapshot(organization_id, engine, bindings))
            folder = self.database.fetch_one(
                "SELECT id,name FROM folders WHERE id=? AND organization_id=? AND status='ACTIVE'",
                (int(classified.folder_id), organization_id),
            )
            if folder is None:
                raise ValueError("A pasta de destino foi removida ou desativada.")
            values = engine.parse(code)
            output, _all_metadata = self._display_fields(definition, values)
            document_name, naming_locale = engine.document_name(values, active_locale)
            return {"organization_id": organization_id, "code": code, "pattern_id": None,
                    "pattern_key": pattern_key, "pattern_version": definition["version"],
                    "definition": definition, "indices": classified.indexes,
                    "metadata": {key: self._json_value(value) for key, value in classified.metadata.items()},
                    "index_origins": classified.origins, "fields": output,
                    "folder_id": folder["id"], "folder_name": folder["name"],
                    "document_name": document_name, "naming_locale": naming_locale}
        values = engine.parse(code)
        active = self.database.fetch_all(
            "SELECT pattern_key,definition_json FROM document_patterns "
            "WHERE organization_id=? AND status='ACTIVE' AND pattern_key<>?",
            (organization_id, pattern_key))
        for row in active:
            try:
                other_definition = json.loads(row["definition_json"])
                self._engine_definition(other_definition, row["pattern_key"]).parse(code)
            except ValueError:
                continue
            raise ValueError(f"Ensaio ambíguo: o código também corresponde ao padrão ativo {row['pattern_key']}.")
        folder = self.database.fetch_one(
            "SELECT id,name FROM folders WHERE id=? AND organization_id=? AND status='ACTIVE'",
            (definition.get("folder_id"), organization_id))
        if folder is None:
            raise ValueError("Pasta de destino indisponível.")
        output, metadata = self._display_fields(definition, values)
        indices, origins = engine.resolve_declared_indexes(values, definition.get("indices"))
        document_name, naming_locale = engine.document_name(values, active_locale)
        return {"organization_id": organization_id, "code": code, "pattern_id": None,
                "pattern_key": pattern_key, "pattern_version": None, "definition": definition,
                "indices": indices, "metadata": metadata, "index_origins": origins,
                "fields": output, "folder_id": folder["id"], "folder_name": folder["name"],
                "document_name": document_name, "naming_locale": naming_locale}

    def interpret(self, organization_id: int, code: str):
        self._authorize(organization_id)
        if self.context is not None:
            self.context.require_organization_permission(organization_id, "document.import")
        if not isinstance(code, str) or not code or len(code) > MAX_CODE:
            raise ValueError("Informe um código documental válido.")
        rows = self.database.fetch_all("SELECT id,pattern_key,version,definition_json FROM document_patterns WHERE organization_id=? AND status='ACTIVE'", (organization_id,))
        matches = []
        for row in rows:
            try:
                definition = json.loads(row["definition_json"])
                engine = self._engine_definition(definition, row["pattern_key"], row["version"])
                if self._uses_original_contract(definition):
                    classified = engine.classify(
                        code, self._bindings_for(row["id"], organization_id, self.database))
                    values = engine.parse(code)
                else:
                    classified = None
                    values = engine.parse(code)
            except ValueError: continue
            matches.append((row, definition, engine, values, classified))
        if not matches: raise ValueError("Código inválido ou padrão ativo não encontrado.")
        if len(matches) != 1: raise ValueError("Código ambíguo: mais de um padrão ativo corresponde.")
        row, definition, engine, values, classified = matches[0]
        if classified is None:
            folder_id = definition.get("folder_id")
        else:
            folder_id = int(classified.folder_id)
        folder = self.database.fetch_one("SELECT id,name FROM folders WHERE id=? AND organization_id=? AND status='ACTIVE'", (folder_id,organization_id))
        if not folder: raise ValueError("Pasta de destino indisponível.")
        output, metadata = self._display_fields(definition, values)
        if classified is not None:
            indices = {key: self._json_value(value) for key, value in classified.indexes.items()}
            origins = dict(classified.origins)
            metadata = {key: self._json_value(value) for key, value in classified.metadata.items()}
        else:
            indices, origins = engine.resolve_declared_indexes(values, definition.get("indices"))
        from PyQt6.QtCore import QCoreApplication
        from app.i18n.translator import language_manager
        generated_name, naming_locale = engine.document_name(
            values, language_manager().language if QCoreApplication.instance() else "pt_BR")
        return {"organization_id":organization_id,"code":code,"pattern_id":row["id"],
                "pattern_key":row["pattern_key"],"pattern_version":row["version"],
                "definition":definition,"indices":indices,"metadata":metadata,
                "index_origins":origins,
                "fields":output,"folder_id":folder["id"],"folder_name":folder["name"],
                "document_name":generated_name,"naming_locale":naming_locale}

    def add_document(self, organization_id: int, code: str, file_path: str, *, sync_cloud=True,
                     source_type="IMPORT", cancelled=None, title=None, progress=None):
        if self.documents is None: raise RuntimeError("Serviço documental indisponível.")
        if progress: progress(1, "Preparando inclusão")
        interpretation = self.interpret(organization_id,code)
        if progress: progress(15, "Código e destino revalidados")
        self.documents._require("document.import",organization_id)
        definition = interpretation["definition"]
        # Revalidate the exact active immutable version immediately before persistence.
        active = self.database.fetch_one("SELECT status,version,definition_sha256 FROM document_patterns WHERE id=? AND organization_id=?",(interpretation["pattern_id"],organization_id))
        digest = hashlib.sha256(json.dumps(definition,ensure_ascii=False,sort_keys=True,separators=(",", ":")).encode()).hexdigest()
        if not active or active["status"] != "ACTIVE" or active["version"] != interpretation["pattern_version"] or active["definition_sha256"] != digest:
            raise ValueError("O padrão mudou; interprete o código novamente.")
        if progress: progress(30, "Nome documental gerado")
        payload = {"original_code":code,"pattern_id":interpretation["pattern_id"],
                   "pattern_version":interpretation["pattern_version"],
                   "indices_json":json.dumps({key: self._json_value(value)
                                               for key, value in interpretation["indices"].items()},
                                              ensure_ascii=False,sort_keys=True),
                   "metadata_json":json.dumps(interpretation["metadata"],ensure_ascii=False,sort_keys=True),
                   "index_origins_json":json.dumps(interpretation["index_origins"],ensure_ascii=False,sort_keys=True)}
        if interpretation.get("document_name"):
            metadata = json.loads(payload["metadata_json"])
            naming_template = definition["naming"]["template"]
            engine = self._engine_definition(definition, interpretation["pattern_key"],
                                             interpretation["pattern_version"])
            masks = {}
            for token in re.findall(r"\{([^{}]+)\}", naming_template):
                field_name, _, output_operation = token.partition(":")
                masks[field_name] = {"input": engine.fields[field_name].get("format"),
                                     "output": output_operation or "default"}
            metadata["_naming"] = {"locale": interpretation["naming_locale"],
                                   "template": naming_template, "masks": masks,
                                   "result": interpretation["document_name"]}
            payload["metadata_json"] = json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        presentation = definition.get("presentation", {})
        searchable = [f.get("key", f.get("name")) for f in definition["fields"]
                      if presentation.get("fields", {}).get(f.get("key", f.get("name")), {}).get("searchable", True)
                      and presentation.get("fields", {}).get(f.get("key", f.get("name")), {}).get("visible", True)]
        payload["searchable_fields_json"] = json.dumps(searchable, ensure_ascii=False)
        if interpretation.get("document_name"):
            from pathlib import Path
            title = interpretation["document_name"] + Path(file_path).suffix.lower()
        elif title is None and presentation.get("document_title_template"):
            title = presentation["document_title_template"]
            for key, value in interpretation["metadata"].items():
                title = title.replace("{" + key + "}", str(value))
        if title is None:
            title = next((str(interpretation["metadata"][f.get("key", f.get("name"))])
                          for f in definition["fields"] if f.get("name_field")), None)
        if title is None and self._uses_original_contract(definition):
            safe_key = interpretation["pattern_key"]
            suffix = hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]
            title = f"{safe_key}-{suffix}"
        if title is None:
            title = code
        title = " ".join(str(title).split())[:240]
        if not title or "/" in title or "\\" in title or any(ord(char) < 32 for char in title):
            raise ValueError("O título amigável do documento é inválido.")
        def validate_import_state():
            self.documents._require("document.import", organization_id)
            fresh = self.interpret(organization_id, code)
            if (fresh["pattern_id"] != interpretation["pattern_id"]
                    or fresh["pattern_version"] != interpretation["pattern_version"]
                    or fresh["folder_id"] != interpretation["folder_id"]):
                raise ValueError("O padrão ou o destino mudou; interprete o código novamente.")
        if progress: progress(-1, "Verificando integridade e gravando documento")
        document = self.documents.import_document(file_path,interpretation["folder_id"],organization_id=organization_id,
            title=title,source_type=source_type,sync_cloud=sync_cloud,cancelled=cancelled,
            classification=payload,validate_before_commit=validate_import_state)
        if progress: progress(100, "Inclusão local concluída")
        return document
