"""Strict JSONC reader used by the Studio editor and document interpreter.

Comments are blanked without changing line breaks or quoted content, so JSON
parser locations remain useful to administrators and the original source can
be stored independently from the executable object.
"""
from __future__ import annotations

import json


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Propriedade JSON duplicada: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"Constante JSON inválida: {value}")


def strip_jsonc_comments(source: str) -> str:
    if not isinstance(source, str):
        raise ValueError("A definição documental deve ser texto.")
    out = list(source)
    i, n = 0, len(source)
    in_string = escaped = False
    while i < n:
        char = source[i]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            i += 1
            continue
        if char == '"':
            in_string = True
            i += 1
            continue
        if char == "/" and i + 1 < n and source[i + 1] in ("/", "*"):
            block = source[i + 1] == "*"
            start = i
            out[i] = out[i + 1] = " "
            i += 2
            if block:
                while i < n and not (source[i - 1] == "*" and source[i] == "/"):
                    if source[i] not in "\r\n":
                        out[i] = " "
                    i += 1
                if i >= n:
                    line = source.count("\n", 0, start) + 1
                    raise ValueError(f"Comentário de bloco não encerrado na linha {line}.")
                out[i] = " "
                i += 1
            else:
                while i < n and source[i] not in "\r\n":
                    out[i] = " "
                    i += 1
            continue
        i += 1
    return "".join(out)


def loads_jsonc(source: str):
    cleaned = strip_jsonc_comments(source)
    try:
        return json.loads(cleaned, object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise ValueError(f"JSON inválido: {exc}") from exc
