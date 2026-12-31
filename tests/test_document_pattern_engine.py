import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.utils.jsonc import loads_jsonc
from app.services.document_pattern_engine import DocumentPattern, FolderBinding, PatternError

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "studio" / "examples"


@pytest.fixture
def rh():
    return DocumentPattern((EXAMPLES / "rh.json").read_text(encoding="utf-8"))


@pytest.fixture
def folders():
    return [FolderBinding(**row) for row in json.loads((EXAMPLES / "rh_folders.json").read_text(encoding="utf-8"))]


@pytest.mark.parametrize(("code", "target"), [
    ("65_RH_2_001058_RESCISAO_01112026_01122026", "sp-rh-2"),
    ("70_RH_3_001058_RESCISAO_01112026_01122026", "mg-rh-3"),
])
def test_rh_classification(rh, folders, code, target):
    result = rh.classify(code, folders)
    assert result.folder_id == target
    assert result.metadata["matricula"] == "001058"
    assert result.metadata["data_admissao"] == date(2026, 11, 1)
    assert result.origins["unidade"] == target[:2]
    assert result.origins["setor"] == target[:2] + "-rh"
    assert result.original_code == code


def test_original_rh_rescission_example_preserves_contract(rh, folders):
    code = "65_RH_4_1024_RESCISAO_01012024_01122026"
    result = rh.classify(code, folders)
    assert result.pattern == "Recursos Humanos"
    assert result.version == 1
    assert result.folder_id == "sp-rh-4"
    assert result.indexes == {"unidade": 65, "setor": "RH", "tipo_documental": 4}
    assert result.metadata == {
        "matricula": "1024", "descricao": "RESCISAO",
        "data_admissao": date(2024, 1, 1), "data_demissao": date(2026, 12, 1),
    }
    assert result.origins == {"unidade": "sp", "setor": "sp-rh", "tipo_documental": "sp-rh-4"}


def test_original_rh_rescission_example_rejects_chronology_and_unconfigured_unit(rh, folders):
    with pytest.raises(PatternError, match="demissão"):
        rh.classify("65_RH_4_1024_RESCISAO_01122026_01012024", folders)
    with pytest.raises(PatternError, match="valor não permitido"):
        rh.classify("80_RH_4_1024_RESCISAO_01012024_01122026", folders)


@pytest.mark.parametrize("code", [
    "65_RH_2_1058_RESCISAO_31112026_01122026",
    "65_RH_2_1058_RESCISAO_01122026_01112026",
    "65_RH_9_1058_RESCISAO_01112026_01122026",
    "65_RH_2__RESCISAO_01112026_01122026",
    "65_RH_2_00_1058_RESCISAO_01112026_01122026",
    "SP_RH_2_1058_RESCISAO_01112026_01122026",
    "80_RH_2_1058_RESCISAO_01112026_01122026",
])
def test_invalid_code(rh, folders, code):
    with pytest.raises(PatternError):
        rh.classify(code, folders)


def test_duplicate_and_missing_destination(rh, folders):
    with pytest.raises(PatternError, match="duplicados"):
        rh.resolve_bindings(folders + [FolderBinding("duplicate", "sp-rh", {"tipo_documental": 2}, True)])
    with pytest.raises(PatternError, match="incompletos"):
        rh.resolve_bindings(folders + [FolderBinding("incomplete", "sp-rh", {}, True)])


def test_cycle_and_override(rh, folders):
    with pytest.raises(PatternError, match="Ciclo"):
        rh.resolve_bindings([FolderBinding("a", "b", {}), FolderBinding("b", "a", {})])
    with pytest.raises(PatternError, match="sobrepõe"):
        rh.resolve_bindings(folders + [FolderBinding("override", "sp-rh", {"unidade": 70})])


def test_no_inheritance_and_missing_parent(rh):
    with pytest.raises(PatternError, match="não encontrada"):
        rh.resolve_bindings([FolderBinding("a", "other-org", {}, inherit=False)])
    with pytest.raises(PatternError, match="incompletos"):
        rh.resolve_bindings([FolderBinding("a", None, {"unidade": 65}),
                             FolderBinding("b", "a", {"setor": "RH", "tipo_documental": 2}, True, False)])


@pytest.mark.parametrize("source", ["{", '{"name":"a","name":"b"}', '{"x":NaN}', "[]"])
def test_invalid_json(source):
    with pytest.raises(PatternError):
        DocumentPattern(source)


def test_generic_types_and_order():
    pattern = DocumentPattern(json.dumps({
        "name": "Outro", "version": 1, "separator": "|",
        "fields": [
            {"name": "chave", "type": "string"},
            {"name": "valor", "type": "decimal", "min": "0.10"},
            {"name": "ativo", "type": "bool"},
            {"name": "observacao", "type": "string", "required": False},
        ],
        "classification": ["chave"],
    }))
    result = pattern.classify("ABC|12.30|true|", [FolderBinding("id", None, {"chave": "ABC"}, True)])
    assert result.metadata == {"valor": Decimal("12.30"), "ativo": True, "observacao": None}
    with pytest.raises(PatternError):
        pattern.parse("ABC|0.01|true|")


def test_invalid_semantic_definition():
    obj = {"name": "x", "version": 1, "separator": "_",
           "fields": [{"name": "x", "type": "int"}, {"name": "y", "type": "string"}],
           "classification": ["x"], "validation": [{"left": "x", "operator": "==", "right": "y"}]}
    with pytest.raises(PatternError, match="tipos distintos"):
        DocumentPattern(json.dumps(obj))


@pytest.mark.parametrize(("locale", "expected"), [
    ("pt-BR", "RESCISAO 01-12-2026"),
    ("en-US", "RESCISAO 12-01-2026"),
    ("en-GB", "RESCISAO 01-12-2026"),
    ("de-DE", "RESCISAO 01.12.2026"),
    ("ja-JP", "RESCISAO 2026-12-01"),
])
def test_declarative_naming_formats_typed_dates_for_region(locale, expected):
    pattern = DocumentPattern(json.dumps({
        "name": "Generic", "version": 1, "separator": "_",
        "fields": [{"name": "description", "type": "string"},
                   {"name": "date", "type": "date", "format": "ddMMyyyy"}],
        "classification": ["description"],
        "naming": {"locale": locale, "template": "{description:upper} {date:date.short}"},
    }))
    assert pattern.document_name(pattern.parse("rescisaO_01122026")) == (expected, locale)


def v2_definition():
    return {
        "schema_version": 2, "name": "Generic", "version": 1,
        "code_definition": {"separator": "_", "escape": "\\", "parts": [
            "classification", "matricula", "descricao", "data_inicial", "data_final",
            "quantidade", "saldo", "ativo"]},
        "classification": ["regiao", "orgao", "setor", "tipo"],
        "fields": [
            {"key": "regiao", "type": "string"},
            {"key": "orgao", "type": "string"},
            {"key": "setor", "type": "string"},
            {"key": "tipo", "type": "string"},
            {"key": "matricula", "type": "string"},
            {"key": "descricao", "type": "string"},
            {"key": "data_inicial", "type": "date", "format": "yyyy-MM-dd", "required": False},
            {"key": "data_final", "type": "date", "format": "yyyy-MM-dd", "required": False},
            {"key": "quantidade", "type": "int"},
            {"key": "saldo", "type": "decimal"},
            {"key": "ativo", "type": "bool"},
        ],
    }


def test_v2_jsonc_escaped_parts_optional_values_and_dynamic_classification_depth():
    pattern = DocumentPattern('''{
      // These comment markers remain inside strings: "//literal" and "/*literal*/"
      "schema_version": 2, /* contract comment */
      "name": "Generic // label /* still text */", "version": 1,
      "code_definition": {"separator":"_", "escape":"\\\\", "parts":["classification","matricula","descricao","data_inicial","data_final","quantidade","saldo","ativo"]},
      "classification": ["regiao","orgao","setor","tipo"],
      "fields": [
        {"key":"regiao","type":"string"}, {"key":"orgao","type":"string"},
        {"key":"setor","type":"string"}, {"key":"tipo","type":"string"},
        {"key":"matricula","type":"string"}, {"key":"descricao","type":"string"},
        {"key":"data_inicial","type":"date","format":"yyyy-MM-dd","required":false},
        {"key":"data_final","type":"date","format":"yyyy-MM-dd","required":false},
        {"key":"quantidade","type":"int"}, {"key":"saldo","type":"decimal"},
        {"key":"ativo","type":"bool"}
      ]
    }''')
    values = {"regiao":"N", "orgao":"RH", "setor":"Pessoas_RH", "tipo":"Rescisão",
              "matricula":"001024", "descricao":"fim_doc\\lote", "data_inicial":date(2025, 1, 2),
              "data_final":None, "quantidade":12, "saldo":Decimal("10.50"), "ativo":True}
    code = pattern.encode(values)
    assert pattern.name == "Generic // label /* still text */"
    parsed = pattern.parse(code)
    assert parsed["matricula"] == "001024"
    assert parsed["descricao"] == values["descricao"]
    assert parsed["data_inicial"] == date(2025, 1, 2)
    with pytest.raises(PatternError, match="componente vazio é ambíguo"):
        pattern.parse(code.replace("_\\e_", "__", 1))
    folders = [
        FolderBinding("a", None, {"regiao":"N"}),
        FolderBinding("b", "a", {"orgao":"RH"}),
        FolderBinding("c", "b", {"setor":"Pessoas_RH"}),
        FolderBinding("d", "c", {"tipo":"Rescisão"}, destination=True),
    ]
    result = pattern.classify(code, folders)
    assert result.folder_id == "d"
    assert result.metadata == {"matricula":"001024", "descricao":"fim_doc\\lote",
                               "data_inicial":date(2025, 1, 2), "data_final":None,
                               "quantidade":12, "saldo":Decimal("10.50"), "ativo":True}
    assert result.indexes == {"regiao":"N", "orgao":"RH", "setor":"Pessoas_RH", "tipo":"Rescisão"}


@pytest.mark.parametrize("source", [
    '{"name":"a", /* never closes',
    '{"name":"a", "name":"b"}',
    '{"value":"// text", "nested":{"x":1,"x":2}}',
    '{"value":"/* text */",}',
])
def test_jsonc_rejects_invalid_comments_duplicates_and_json(source):
    with pytest.raises(PatternError):
        DocumentPattern(source)


def test_v2_rejects_malformed_or_ambiguous_part_definition():
    definition = v2_definition()
    definition["code_definition"]["parts"] = ["classification", "matricula", "matricula"]
    with pytest.raises(PatternError, match="repetidos"):
        DocumentPattern(json.dumps(definition))
    definition = v2_definition()
    pattern = DocumentPattern(json.dumps(definition))
    with pytest.raises(PatternError, match="campo obrigatório"):
        pattern.parse('["N","RH","Pessoas","4"]_\\e_desc_\\e_\\e_1_10.50_true')
    for invalid in ("x", "[]_001024_desc_\\e_\\e", "[]_001024_desc_\\q_\\e"):
        with pytest.raises(PatternError):
            pattern.parse(invalid)


def test_v1_explicit_schema_version_remains_supported(rh):
    source = (EXAMPLES / "rh.json").read_text(encoding="utf-8")
    obj = json.loads(source)
    obj["schema_version"] = 1
    assert DocumentPattern(json.dumps(obj)).parse(
        "65_RH_4_001024_RESCISAO_01012024_01122026")["matricula"] == "001024"
    obj["schema_version"] = True
    with pytest.raises(PatternError, match="schema_version"):
        DocumentPattern(json.dumps(obj))


def test_v2_escapes_separator_used_by_configured_date_format():
    pattern = DocumentPattern(json.dumps({
        "schema_version": 2, "name": "date", "version": 1,
        "code_definition": {"separator":"/", "escape":"\\", "parts":["classification","date"]},
        "classification": ["area"],
        "fields": [{"key":"area", "type":"string"},
                   {"key":"date", "type":"date", "format":"dd/MM/yyyy"}],
    }))
    value = date(2026, 12, 31)
    code = pattern.encode({"area":"RH", "date":value})
    assert "\\u00002F" in code
    assert pattern.parse(code)["date"] == value


def test_v2_round_trip_handles_separator_prefixes_and_typed_classification():
    definition = {
        "schema_version": 2, "name": "Typed", "version": 1,
        "code_definition": {"separator": "__", "escape": "\\", "parts": ["classification", "text", "optional", "amount"]},
        "classification": ["active", "signed"],
        "fields": [
            {"key": "active", "type": "bool"},
            {"key": "signed", "type": "date", "format": "ddMMyyyy"},
            {"key": "text", "type": "string"},
            {"key": "optional", "type": "string", "required": False},
            {"key": "amount", "type": "decimal"},
        ],
    }
    pattern = DocumentPattern(json.dumps(definition))
    values = {"active": True, "signed": date(2026, 12, 29), "text": "abc_",
              "optional": None, "amount": Decimal("1E+2")}
    code = pattern.encode(values)
    assert pattern.parse(code) == {**values, "amount": Decimal("100")}


@pytest.mark.parametrize("field", [
    {"key": "original", "name": "text", "type": "string"},
    {"key": [], "type": "string"},
    {"key": {}, "type": "string"},
])
def test_v2_rejects_conflicting_or_unhashable_field_keys(field):
    definition = {
        "schema_version": 2, "name": "Bad", "version": 1,
        "code_definition": {"separator": "_", "escape": "\\", "parts": ["classification", "text"]},
        "classification": ["area"],
        "fields": [{"key": "area", "type": "string"}, field],
    }
    with pytest.raises(PatternError):
        DocumentPattern(json.dumps(definition))


def test_jsonc_valid_definition_duplicate_key_is_rejected_specifically():
    source = json.dumps(v2_definition()).replace('"name": "Generic"', '"name": "Generic", "name": "Duplicate"')
    with pytest.raises(PatternError, match="Propriedade JSON duplicada"):
        DocumentPattern(source)


def test_jsonc_rejects_large_or_deep_input_before_recursive_decode():
    with pytest.raises(ValueError, match="limite"):
        loads_jsonc(" " * 65537)
    with pytest.raises(ValueError, match="profundidade"):
        loads_jsonc("[" * 129 + "0" + "]" * 129)


def test_v2_unknown_escape_is_rejected_with_valid_classification():
    pattern = DocumentPattern(json.dumps(v2_definition()))
    with pytest.raises(PatternError, match="Escape inválido"):
        pattern.parse('["N","RH","People","Personnel"]_001024_desc_\\q_\\e_\\e_12_10.50_true')
