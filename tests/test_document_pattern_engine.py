import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.services.document_pattern_engine import DocumentPattern, FolderBinding, PatternError

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "studio" / "examples"


@pytest.fixture
def rh():
    return DocumentPattern((EXAMPLES / "rh.json").read_text(encoding="utf-8"))


@pytest.fixture
def folders():
    return [FolderBinding(**row) for row in json.loads((EXAMPLES / "rh_folders.json").read_text(encoding="utf-8"))]


@pytest.mark.parametrize(("code", "target"), [
    ("65_RH_2_001058_01112026_01122026", "sp-rh-2"),
    ("70_RH_3_001058_01112026_01122026", "mg-rh-3"),
])
def test_rh_classification(rh, folders, code, target):
    result = rh.classify(code, folders)
    assert result.folder_id == target
    assert result.metadata["matricula"] == "001058"
    assert result.metadata["data_inicial"] == date(2026, 11, 1)
    assert result.origins["unidade"] == target[:2]
    assert result.origins["setor"] == target[:2] + "-rh"
    assert result.original_code == code


@pytest.mark.parametrize("code", [
    "65_RH_2_1058_31112026_01122026",
    "65_RH_2_1058_01122026_01112026",
    "65_RH_9_1058_01112026_01122026",
    "65_RH_2__01112026_01122026",
    "65_RH_2_00_1058_01112026_01122026",
    "SP_RH_2_1058_01112026_01122026",
    "80_RH_2_1058_01112026_01122026",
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
