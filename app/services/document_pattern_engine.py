"""Núcleo puro do Studio: validação, interpretação e ensaio sem efeitos no GED.

Recebe somente a estrutura da organização já autorizada pela camada de serviços.
Não é uma fronteira de autorização, nem persiste/publica padrões.
"""
import json
import re
from dataclasses import dataclass
from datetime import datetime, date
from decimal import Decimal
from operator import eq, ne, lt, le, gt, ge
from types import MappingProxyType
from app.utils.jsonc import MAX_JSON, loads_jsonc

MAX_CODE = 4096
MAX_FIELDS = 64
TYPES = {"string", "int", "decimal", "bool", "date"}
FORMATS = {"ddMMyyyy": ("%d%m%Y", 8), "yyyyMMdd": ("%Y%m%d", 8),
           "dd/MM/yyyy": ("%d/%m/%Y", 10), "yyyy-MM-dd": ("%Y-%m-%d", 10)}
OPS = {"==": eq, "!=": ne, "<": lt, "<=": le, ">": gt, ">=": ge}


class PatternError(ValueError):
    """Configuração, código ou destino inválido."""


def _fail(message):
    raise PatternError(message)


def _keys(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() or obj.keys() - set(required) - set(optional):
        _fail("Objeto JSON com propriedades ausentes ou desconhecidas.")


def _convert(raw, field):
    name, kind = field["name"], field["type"]
    if not isinstance(raw, str):
        _fail(f"{name}: segmento deve ser texto.")
    if not raw:
        if not field.get("required", True):
            return None
        _fail(f"{name}: campo obrigatório.")
    if len(raw) > MAX_CODE:
        _fail(f"{name}: segmento demasiado longo.")
    try:
        if kind == "string":
            if len(raw) > field.get("max_length", MAX_CODE):
                _fail(f"{name}: comprimento excedido.")
            return raw
        if kind == "int":
            if not re.fullmatch(r"[+-]?[0-9]{1,64}", raw):
                raise ValueError()
            return int(raw)
        if kind == "decimal":
            if not re.fullmatch(r"[+-]?[0-9]{1,64}(?:\.[0-9]{1,64})?", raw):
                raise ValueError()
            return Decimal(raw)
        if kind == "bool":
            if raw not in ("true", "false"):
                raise ValueError()
            return raw == "true"
        fmt, size = FORMATS[field["format"]]
        if len(raw) != size or not raw.isascii():
            raise ValueError()
        result = datetime.strptime(raw, fmt).date()
        if result.strftime(fmt) != raw:
            raise ValueError()
        return result
    except PatternError:
        raise
    except (ValueError, ArithmeticError) as exc:
        raise PatternError(f"{name}: valor incompatível com {kind}.") from exc


def _literal(value, field):
    kind = field["type"]
    if kind == "int" and type(value) is int:
        return _convert(str(value), field)
    if kind == "bool" and type(value) is bool:
        return value
    if kind in ("string", "date", "decimal") and isinstance(value, str) and value:
        return _convert(value, field)
    _fail(f"{field['name']}: literal incompatível com {kind}.")


@dataclass(frozen=True)
class FolderBinding:
    """IDs estáveis e índices próprios; apenas destination=True recebe documentos."""
    folder_id: str
    parent_id: str | None
    indexes: dict
    destination: bool = False
    inherit: bool = True


@dataclass(frozen=True)
class Classification:
    pattern: str
    version: int
    original_code: str
    folder_id: str
    indexes: dict
    metadata: dict
    origins: dict


class DocumentPattern:
    """Um padrão compilado; nenhuma posição ou semântica de RH é fixa."""

    def __init__(self, source):
        if not isinstance(source, str) or len(source) > MAX_JSON:
            _fail("JSON ausente ou acima do limite.")
        try:
            obj = loads_jsonc(source)
        except (ValueError, RecursionError) as exc:
            raise PatternError(str(exc)) from exc
        self.schema_version = obj.get("schema_version", 1) if isinstance(obj, dict) else None
        if type(self.schema_version) is not int or self.schema_version not in (1, 2):
            _fail("schema_version deve ser 1 ou 2.")
        self._v2_parts = None
        if self.schema_version == 2:
            _keys(obj, ("schema_version", "name", "version", "code_definition", "classification", "fields"),
                  ("description", "validation", "presentation", "naming"))
            code = obj["code_definition"]
            _keys(code, ("separator", "escape", "parts"))
            sep, escape, parts = code["separator"], code["escape"], code["parts"]
            if (not isinstance(escape, str) or len(escape) != 1 or escape.isalnum()
                    or escape.isspace() or ord(escape) < 32):
                _fail("code_definition.escape deve ser um único caractere não alfanumérico e sem espaço.")
            if (not isinstance(sep, str) or not 1 <= len(sep) <= 8
                    or any(c.isspace() or c.isalnum() or ord(c) < 32 for c in sep)
                    or escape in sep):
                _fail("code_definition.separator deve ter de 1 a 8 caracteres não alfanuméricos, sem espaço e sem o escape.")
            if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_FIELDS or parts.count("classification") != 1:
                _fail("code_definition.parts deve conter classification uma única vez e respeitar o limite de componentes.")
            if any(not isinstance(part, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}|classification", part)
                   for part in parts) or len(set(parts)) != len(parts):
                _fail("code_definition.parts contém componentes inválidos ou repetidos.")
            raw_fields = obj["fields"]
            if not isinstance(raw_fields, list) or not 1 <= len(raw_fields) <= MAX_FIELDS:
                _fail("Quantidade de campos inválida.")
            fields_v2 = []
            for field in raw_fields:
                if not isinstance(field, dict) or "key" not in field:
                    _fail("Cada campo v2 deve declarar key.")
                if not isinstance(field["key"], str):
                    _fail("A chave de cada campo v2 deve ser texto.")
                if "name" in field and field["name"] != field["key"]:
                    _fail("Campos v2 não podem declarar name diferente de key.")
                fields_v2.append({"name": field["key"], **{k: v for k, v in field.items()
                                                              if k not in ("key", "name")}})
            classification = obj["classification"]
            if (not isinstance(classification, list) or not classification
                    or len(classification) > MAX_FIELDS
                    or any(not isinstance(key, str) for key in classification)
                    or len(set(classification)) != len(classification)):
                _fail("classification deve listar chaves únicas de índices sem limite artificial de profundidade.")
            field_names = {field.get("name") for field in fields_v2 if isinstance(field, dict)}
            metadata_names = field_names - set(classification)
            if set(classification) - field_names or set(parts) - {"classification"} != metadata_names:
                _fail("code_definition.parts deve conter cada campo de metadados uma vez; classification agrupa os índices hierárquicos.")
            obj = {"name": obj["name"], "version": obj["version"], "separator": sep,
                   "escape": escape, "parts": parts, "fields": fields_v2,
                   "classification": classification,
                   **{key: obj[key] for key in ("description", "validation", "presentation", "naming") if key in obj}}
            self._v2_parts = tuple(parts)
        elif self.schema_version != 1:
            _fail("schema_version deve ser 1 ou 2.")
        else:
            _keys(obj, ("name", "version", "separator", "fields", "classification"),
                  ("schema_version", "validation", "presentation", "naming"))
        if not isinstance(obj["name"], str) or not obj["name"].strip() or len(obj["name"]) > 100:
            _fail("Nome do padrão inválido.")
        if type(obj["version"]) is not int or not 1 <= obj["version"] <= 2147483647:
            _fail("Versão inválida.")
        sep = obj["separator"]
        if not isinstance(sep, str) or not 1 <= len(sep) <= 8 or any(c.isspace() or c.isalnum() or ord(c) < 32 for c in sep):
            _fail("Separador deve conter de 1 a 8 caracteres não alfanuméricos e sem espaços.")
        fields = obj["fields"]
        if not isinstance(fields, list) or not 1 <= len(fields) <= MAX_FIELDS:
            _fail("Quantidade de campos inválida.")
        definitions = {}
        constraints = {}
        for f in fields:
            _keys(f, ("name", "type"), ("required", "format", "allowed_values", "min", "max", "max_length"))
            name, kind = f["name"], f["type"]
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", name) or name in definitions:
                _fail("Identificador inválido ou duplicado.")
            if not isinstance(kind, str) or kind not in TYPES or type(f.get("required", True)) is not bool:
                _fail(f"{name}: tipo ou obrigatoriedade inválidos.")
            if kind == "date":
                if not isinstance(f.get("format"), str) or f["format"] not in FORMATS:
                    _fail(f"{name}: formato de data não suportado.")
                if self.schema_version != 2 and sep in f["format"]:
                    _fail(f"{name}: separador conflita com o formato da data.")
            elif "format" in f:
                _fail(f"{name}: format só é permitido em datas.")
            if "max_length" in f and (kind != "string" or type(f["max_length"]) is not int or not 1 <= f["max_length"] <= MAX_CODE):
                _fail(f"{name}: max_length inválido.")
            if kind not in ("int", "decimal", "date") and ("min" in f or "max" in f):
                _fail(f"{name}: limites incompatíveis com o tipo.")
            c = {}
            for key in ("min", "max"):
                if key in f:
                    c[key] = _literal(f[key], f)
            if "min" in c and "max" in c and c["min"] > c["max"]:
                _fail(f"{name}: limites invertidos.")
            if "allowed_values" in f:
                values = f["allowed_values"]
                if not isinstance(values, list) or not 1 <= len(values) <= 1024:
                    _fail(f"{name}: lista de valores inválida.")
                c["allowed_values"] = frozenset(_literal(v, f) for v in values)
                for v in values:
                    if self.schema_version != 2 and isinstance(v, str) and sep in v:
                        _fail(f"{name}: valor permitido contém o separador.")
                if any(("min" in c and v < c["min"]) or ("max" in c and v > c["max"]) for v in c["allowed_values"]):
                    _fail(f"{name}: valor permitido fora dos limites.")
            definitions[name] = MappingProxyType(f.copy())
            constraints[name] = c
        keys = obj["classification"]
        if (not isinstance(keys, list) or not keys or any(not isinstance(k, str) or k not in definitions for k in keys)
                or len(set(keys)) != len(keys) or any(not definitions[k].get("required", True) for k in keys)):
            _fail("Índices de classificação devem ser campos obrigatórios, existentes e únicos.")
        rules = obj.get("validation", [])
        if not isinstance(rules, list) or len(rules) > 128:
            _fail("Lista de validações inválida.")
        for rule in rules:
            _keys(rule, ("left", "operator", "right"), ("message",))
            left, right, op = rule["left"], rule["right"], rule["operator"]
            if any(not isinstance(x, str) for x in (left, right, op)) or left not in definitions or right not in definitions or op not in OPS:
                _fail("Regra de validação inválida.")
            if definitions[left]["type"] != definitions[right]["type"]:
                _fail("Comparação entre tipos distintos.")
            if op not in ("==", "!=") and definitions[left]["type"] == "bool":
                _fail("Booleanos aceitam apenas igualdade e diferença.")
            if not isinstance(rule.get("message", ""), str) or len(rule.get("message", "")) > 500:
                _fail("Mensagem de validação inválida.")
        presentation = obj.get("presentation", {})
        _keys(presentation, (), ("name", "document_title_template", "fields", "field_order"))
        if "name" in presentation and (not isinstance(presentation["name"], str)
                                        or not presentation["name"].strip()
                                        or len(presentation["name"]) > 120):
            _fail("Nome amigável do padrão inválido.")
        if "document_title_template" in presentation:
            template = presentation["document_title_template"]
            if not isinstance(template, str) or not template.strip() or len(template) > 255:
                _fail("Modelo do título amigável inválido.")
            tokens = re.findall(r"\{([^{}]+)\}", template)
            if any(token not in definitions for token in tokens) or template.count("{") != len(tokens) or template.count("}") != len(tokens):
                _fail("O título amigável contém referências de campo inválidas.")
        configured_fields = presentation.get("fields", {})
        if not isinstance(configured_fields, dict) or len(configured_fields) > MAX_FIELDS:
            _fail("Configuração de apresentação dos campos inválida.")
        allowed_config = {"label", "visible", "editable", "fixed_value", "default_value",
                          "help_text", "validation_message", "value_labels", "searchable"}
        for key, config in configured_fields.items():
            if key not in definitions:
                _fail("A apresentação aponta para um campo inexistente.")
            _keys(config, (), allowed_config)
            if "label" in config and (not isinstance(config["label"], str)
                                      or not config["label"].strip() or len(config["label"]) > 100):
                _fail(f"{key}: rótulo amigável inválido.")
            for flag in ("visible", "editable", "searchable"):
                if flag in config and type(config[flag]) is not bool:
                    _fail(f"{key}: configuração {flag} deve ser booleana.")
            if "help_text" in config and (not isinstance(config["help_text"], str) or len(config["help_text"]) > 500):
                _fail(f"{key}: texto de orientação inválido.")
            if "validation_message" in config and (not isinstance(config["validation_message"], str) or len(config["validation_message"]) > 500):
                _fail(f"{key}: mensagem de validação inválida.")
            if "fixed_value" in config and "default_value" in config:
                _fail(f"{key}: informe valor fixo ou predefinido, não ambos.")
            fixed = config.get("fixed_value", config.get("default_value"))
            if fixed is not None:
                if not isinstance(fixed, str):
                    _fail(f"{key}: valores de apresentação devem ser segmentos de texto.")
                value = _convert(fixed, definitions[key])
                constraint = constraints[key]
                if "allowed_values" in constraint and value not in constraint["allowed_values"]:
                    _fail(f"{key}: valor predefinido não permitido.")
            if config.get("visible", True) is False and fixed is None:
                _fail(f"{key}: campos ocultos precisam de valor fixo ou predefinido.")
            if config.get("editable", True) is False and fixed is None:
                _fail(f"{key}: campos somente leitura precisam de valor fixo ou predefinido.")
            labels = config.get("value_labels", {})
            if not isinstance(labels, dict) or len(labels) > 1024 or any(
                not isinstance(label, str) or len(label) > 100 for label in labels.values()
            ):
                _fail(f"{key}: rótulos para valores técnicos inválidos.")
            if labels and "allowed_values" not in constraints[key]:
                _fail(f"{key}: rótulos de valores exigem valores permitidos.")
        order = presentation.get("field_order", list(definitions))
        if (not isinstance(order, list) or len(order) != len(definitions)
                or set(order) != set(definitions) or len(set(order)) != len(order)):
            _fail("A ordem de apresentação precisa listar cada campo uma única vez.")
        self.name, self.version, self.separator = obj["name"], obj["version"], sep
        self.escape = obj.get("escape")
        self.fields = MappingProxyType(definitions)
        self.classification = tuple(keys)
        self._constraints = constraints
        self._rules = tuple(MappingProxyType(r.copy()) for r in rules)
        self.presentation = presentation
        self.naming = obj.get("naming", {})
        if self.naming:
            _keys(self.naming, ("template",), ("locale",))
            template = self.naming["template"]
            locale = self.naming.get("locale", "system")
            if not isinstance(template, str) or not template.strip() or len(template) > 240:
                _fail("Modelo de nome documental inválido.")
            if not isinstance(locale, str) or locale not in {"system", "pt-BR", "en-US", "en-GB", "de-DE", "ja-JP", "es-ES"}:
                _fail("Localização de nome documental não suportada.")
            tokens = re.findall(r"\{([^{}]+)\}", template)
            if not tokens or template.count("{") != len(tokens) or template.count("}") != len(tokens):
                _fail("Modelo de nome deve referenciar ao menos um campo.")
            for token in tokens:
                field_name, _, operation = token.partition(":")
                if field_name not in definitions:
                    _fail("Modelo de nome referencia campo inexistente.")
                kind = definitions[field_name]["type"]
                supported = {"string": {"", "upper", "lower"}, "int": {"", "number"},
                             "decimal": {"", "number"}, "date": {"", "date.short"},
                             "bool": {"", "bool.label"}}
                if operation not in supported[kind]:
                    _fail(f"Operação de nome incompatível com {field_name}.")

    def _check(self, name, value):
        if value is None:
            return
        c = self._constraints[name]
        if "allowed_values" in c and value not in c["allowed_values"]:
            _fail(f"{name}: valor não permitido.")
        if ("min" in c and value < c["min"]) or ("max" in c and value > c["max"]):
            _fail(f"{name}: valor fora dos limites.")

    def parse(self, code):
        if not isinstance(code, str) or len(code) > MAX_CODE or any(ord(c) < 32 for c in code):
            _fail("Código documental inválido ou acima do limite.")
        if self._v2_parts is None:
            parts = code.split(self.separator)
            if len(parts) != len(self.fields):
                _fail("Quantidade de segmentos incompatível; o separador não pode ocorrer dentro dos valores.")
            values_by_name = dict(zip(self.fields, parts))
        else:
            parts = self._split_escaped(code)
            if len(parts) != len(self._v2_parts):
                _fail("Quantidade de componentes incompatível com code_definition.parts.")
            values_by_name = {}
            for token, encoded in zip(self._v2_parts, parts):
                if token != "classification" and encoded == self.escape + "e":
                    if self.fields[token].get("required", True):
                        _fail(f"{token}: campo obrigatório não pode usar o marcador de ausência.")
                    values_by_name[token] = ""
                    continue
                raw = self._decode_component(encoded)
                if token == "classification":
                    try:
                        class_raw = json.loads(raw)
                    except (ValueError, TypeError) as exc:
                        raise PatternError("Componente classification deve ser um array JSON de valores textuais.") from exc
                    if (not isinstance(class_raw, list) or len(class_raw) != len(self.classification)
                            or any(not isinstance(value, str) for value in class_raw)):
                        _fail("Componente classification deve conter exatamente os índices declarados.")
                    values_by_name.update(zip(self.classification, class_raw))
                else:
                    if raw == "" and not self.fields[token].get("required", True):
                        _fail(f"{token}: componente vazio é ambíguo; use o marcador \\e para ausência.")
                    values_by_name[token] = raw
            if set(values_by_name) != set(self.fields):
                _fail("code_definition.parts não produziu todos os campos declarados.")
        result = {}
        for name, field in self.fields.items():
            raw = values_by_name[name]
            value = _convert(raw, field)
            self._check(name, value)
            result[name] = value
        for rule in self._rules:
            left, right = result[rule["left"]], result[rule["right"]]
            if left is None or right is None or not OPS[rule["operator"]](left, right):
                _fail(rule.get("message") or "Condição de validação não satisfeita.")
        return result

    def _split_escaped(self, code):
        """Split components while accepting only escaped separator/escape data."""
        result, current, i = [], [], 0
        while i < len(code):
            if code.startswith(self.separator, i):
                result.append("".join(current)); current = []; i += len(self.separator)
                continue
            char = code[i]
            if char == self.escape:
                if (code.startswith(self.escape + "u", i)
                        and len(code) >= i + 8
                        and re.fullmatch(r"[0-9A-Fa-f]{6}", code[i + 2:i + 8])):
                    decoded = chr(int(code[i + 2:i + 8], 16))
                    if decoded not in self.separator:
                        _fail("Escape Unicode inválido para este separador.")
                    current.extend(code[i:i + 8]); i += 8
                    continue
                if code.startswith(self.separator, i + 1):
                    current.extend((self.escape, self.separator)); i += 1 + len(self.separator)
                    continue
                if i + 1 < len(code) and code[i + 1] in (self.escape, "e"):
                    current.extend((self.escape, code[i + 1])); i += 2
                    continue
                if i + 1 < len(code) and code[i + 1] in self.separator:
                    current.extend((self.escape, code[i + 1])); i += 2
                    continue
                _fail("Escape inválido: use o escape antes do separador ou do próprio escape.")
            current.append(char); i += 1
        result.append("".join(current))
        return result

    def _decode_component(self, encoded):
        result, i = [], 0
        while i < len(encoded):
            if encoded[i] != self.escape:
                result.append(encoded[i]); i += 1
            elif encoded.startswith(self.separator, i + 1):
                result.append(self.separator); i += 1 + len(self.separator)
            elif (encoded.startswith(self.escape + "u", i)
                  and len(encoded) >= i + 8
                  and re.fullmatch(r"[0-9A-Fa-f]{6}", encoded[i + 2:i + 8])):
                decoded = chr(int(encoded[i + 2:i + 8], 16))
                if decoded not in self.separator:
                    _fail("Escape Unicode inválido para este separador.")
                result.append(decoded); i += 8
            elif i + 1 < len(encoded) and encoded[i + 1] == self.escape:
                result.append(self.escape); i += 2
            elif i + 1 < len(encoded) and encoded[i + 1] in self.separator:
                result.append(encoded[i + 1]); i += 2
            elif i + 1 < len(encoded) and encoded[i + 1] == "e":
                _fail("O marcador \\e só pode representar um componente opcional ausente.")
            else:
                _fail("Escape inválido: use o escape antes do separador ou do próprio escape.")
        return "".join(result)

    def encode(self, values):
        """Build a v2 code from already typed values without losing string text."""
        if self._v2_parts is None:
            _fail("Codificação explícita está disponível apenas para schema_version 2.")
        if not isinstance(values, dict):
            _fail("Valores para codificação devem ser um objeto.")
        output = []
        for part in self._v2_parts:
            if part == "classification":
                raw = json.dumps([self._format_typed(values.get(key), self.fields[key])
                                  for key in self.classification],
                                 ensure_ascii=False, separators=(",", ":"))
            else:
                value = values.get(part)
                if value is None:
                    raw = ""
                elif value == "":
                    _fail(f"{part}: string vazia não é codificável; use None para campo opcional ausente.")
                else:
                    raw = self._format_typed(value, self.fields[part])
            # Encode separator characters as fixed-width Unicode escapes. A
            # simple escape-character pair is ambiguous at a multi-char
            # separator boundary (for example `\___`).
            raw = "".join(self.escape + self.escape if char == self.escape else
                          self.escape + "u" + format(ord(char), "06X")
                          if char in self.separator else char for char in raw)
            if raw == "" and not self.fields[part].get("required", True):
                raw = self.escape + "e"
            output.append(raw)
        code = self.separator.join(output)
        self.parse(code)
        return code

    @staticmethod
    def _format_typed(value, field):
        kind = field["type"]
        if kind == "string" and isinstance(value, str):
            if len(value) > field.get("max_length", MAX_CODE):
                _fail(f"{field['name']}: comprimento excedido.")
            return value
        if kind == "int" and type(value) is int:
            return str(value)
        if kind == "decimal" and isinstance(value, Decimal) and value.is_finite():
            return format(value, "f")
        if kind == "bool" and type(value) is bool:
            return "true" if value else "false"
        if kind == "date" and isinstance(value, date):
            return value.strftime(FORMATS[field["format"]][0])
        _fail(f"{field['name']}: valor tipado incompatível com {kind}.")

    def resolve_declared_indexes(self, values, specifications=None):
        """Resolve definition-level field indexes through this canonical engine.

        The original Studio contract resolves folder bindings in
        ``_resolve_indexes``. This adapter exists for already-published
        beta.10 definitions, whose indexes are declared as field references.
        It intentionally reuses the same parsed values and origin vocabulary.
        """
        if specifications is None:
            specifications = [
                {"key": name, "field": name}
                for name, field in self.fields.items()
                if field.get("index", True)
            ]
        if not isinstance(specifications, list) or len(specifications) > 100:
            _fail("Lista de índices inválida.")
        by_key = {}
        for item in specifications:
            if (not isinstance(item, dict) or set(item) not in
                    ({"key", "field"}, {"key", "inherits"})
                    or not isinstance(item.get("key"), str) or not item["key"]
                    or len(item["key"]) > 64 or item["key"] in by_key):
                _fail("Vínculo de índice inválido.")
            if "field" in item and item["field"] not in self.fields:
                _fail("Índice aponta para campo inexistente.")
            by_key[item["key"]] = item
        cache, origins, visiting = {}, {}, set()

        def resolve(key):
            if key in cache:
                return cache[key]
            if key not in by_key or key in visiting:
                _fail("Referência ou ciclo inválido na herança de índices.")
            visiting.add(key)
            item = by_key[key]
            if "field" in item:
                field = item["field"]
                if field not in values:
                    _fail("Valor do campo indexado não foi interpretado.")
                value, origin = values[field], "DOCUMENT_CODE"
            else:
                value, origin = resolve(item["inherits"]), "INHERITED"
            visiting.remove(key)
            cache[key], origins[key] = value, origin
            return value

        for key in by_key:
            resolve(key)
        return cache, origins

    def _resolve_indexes(self, folders):
        """Valida árvore e acumula índices próprios com as respectivas origens."""
        by_id = {}
        for folder in folders:
            if not isinstance(folder, FolderBinding) or not isinstance(folder.folder_id, str) or not folder.folder_id or folder.folder_id in by_id:
                _fail("ID de pasta inválido ou duplicado.")
            if folder.parent_id is not None and not isinstance(folder.parent_id, str):
                _fail("ID de pasta superior inválido.")
            if not isinstance(folder.indexes, dict) or type(folder.inherit) is not bool or type(folder.destination) is not bool:
                _fail("Vínculo de pasta inválido.")
            by_id[folder.folder_id] = folder
            if len(by_id) > 10000:
                _fail("Limite de vínculos excedido.")
        cache = {}
        def effective(folder_id, visiting):
            if folder_id in visiting or len(visiting) >= 128:
                _fail("Ciclo ou profundidade excessiva na estrutura de pastas.")
            if folder_id in cache:
                return cache[folder_id]
            if folder_id not in by_id:
                _fail("Pasta superior não encontrada no escopo.")
            folder = by_id[folder_id]
            values, origins = {}, {}
            if folder.parent_id is not None:
                pv, po = effective(folder.parent_id, visiting | {folder_id})
                if folder.inherit:
                    values, origins = pv.copy(), po.copy()
            for name, raw in folder.indexes.items():
                if name not in self.classification:
                    _fail(f"Índice de pasta não declarado: {name}")
                if self.schema_version != 2 and isinstance(raw, str) and self.separator in raw:
                    _fail(f"{name}: índice contém o separador.")
                value = _literal(raw, self.fields[name])
                self._check(name, value)
                if name in values:
                    _fail(f"Índice próprio sobrepõe índice herdado: {name}")
                values[name], origins[name] = value, folder_id
            cache[folder_id] = (values, origins)
            return cache[folder_id]
        for folder_id in by_id:
            effective(folder_id, set())
        return by_id, cache

    def effective_indexes(self, folders, folder_id):
        _, cache = self._resolve_indexes(folders)
        if folder_id not in cache:
            _fail("Pasta não encontrada no escopo.")
        values, origins = cache[folder_id]
        return values.copy(), origins.copy()

    def resolve_bindings(self, folders):
        """Valida destinos explícitos e retorna chave -> (ID, origem por índice)."""
        by_id, cache = self._resolve_indexes(folders)
        destinations = {}
        for folder in by_id.values():
            values, origins = cache[folder.folder_id]
            if not folder.destination:
                continue
            if any(k not in values for k in self.classification):
                _fail("Destino com índices de classificação incompletos.")
            key = tuple(values[k] for k in self.classification)
            if key in destinations:
                _fail("Destinos duplicados para a mesma chave de classificação.")
            destinations[key] = (folder.folder_id, origins.copy())
        return destinations

    def classify(self, code, folders):
        values = self.parse(code)
        destinations = self.resolve_bindings(folders)
        key = tuple(values[k] for k in self.classification)
        if key not in destinations:
            _fail("Nenhum destino para a chave de classificação.")
        folder_id, origins = destinations[key]
        return Classification(self.name, self.version, code, folder_id,
                              {k: values[k] for k in self.classification},
                              {k: v for k, v in values.items() if k not in self.classification},
                              origins)

    def document_name(self, values, locale="system"):
        """Render a stable, safe document title from already parsed values."""
        if not self.naming:
            return None, None
        configured = self.naming.get("locale", "system")
        if configured == "system":
            locale = {"pt_BR": "pt-BR", "en": "en-US", "es": "es-ES"}.get(locale, "pt-BR")
        else:
            locale = configured
        date_formats = {"pt-BR": ("%d/%m/%Y", "-"), "en-US": ("%m/%d/%Y", "-"),
                        "en-GB": ("%d/%m/%Y", "-"), "de-DE": ("%d.%m.%Y", "."),
                        "ja-JP": ("%Y/%m/%d", "-") , "es-ES": ("%d/%m/%Y", "-")}
        fmt, safe_sep = date_formats[locale]
        template = self.naming["template"]
        def replace(match):
            field_name, _, operation = match.group(1).partition(":")
            value = values[field_name]
            kind = self.fields[field_name]["type"]
            if value is None:
                return ""
            if kind == "date":
                if operation == "date.short":
                    return value.strftime(fmt).replace("/", safe_sep)
                return value.isoformat()
            if operation == "upper": return str(value).upper()
            if operation == "lower": return str(value).lower()
            if operation == "number" and kind == "decimal":
                return f"{value:.2f}".replace(".", "," if locale in {"pt-BR", "de-DE", "es-ES"} else ".")
            if operation == "bool.label":
                labels = {"pt-BR": ("ATIVO", "INATIVO"), "en-US": ("ACTIVE", "INACTIVE"),
                          "en-GB": ("ACTIVE", "INACTIVE"), "es-ES": ("ACTIVO", "INACTIVO"),
                          "de-DE": ("AKTIV", "INAKTIV"), "ja-JP": ("有効", "無効")}
                return labels[locale][0 if value else 1]
            return str(value)
        title = re.sub(r"\{([^{}]+)\}", replace, template)
        title = " ".join(title.split())
        invalid = set('<>:"/\\|?*')
        stem = title.rstrip(" .").split(".", 1)[0].upper()
        reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                    *(f"LPT{i}" for i in range(1, 10))}
        if (not title or title != title.rstrip(" .") or any(char in invalid for char in title)
                or any(ord(c) < 32 for c in title) or stem in reserved):
            _fail("Nome documental gerado inválido.")
        return title[:220], locale
