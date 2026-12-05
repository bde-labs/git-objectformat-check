"""Load a version 1 fixture file into a dict, or raise InputError."""
import json
import math
import re
from typing import Any, Dict, List, Tuple

MAX_BYTES = 4 * 1024 * 1024
MAX_INT_DIGITS = 20
MAX_DEPTH = 100
_SPECIAL = re.compile(r'[\[\]{}"\\]')
REQUIRED = ("fixtureVersion", "repositoryFormatVersion", "refs")
OPTIONAL = ("objectFormat", "compatObjectFormat", "github")


class InputError(Exception):
    pass


class _Reject(ValueError):
    pass


def _pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise _Reject("duplicate key " + json.dumps(key) + " in a JSON object")
        out[key] = value
    return out


def _constant(name: str) -> Any:
    raise _Reject(name + " is not allowed")


def _float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise _Reject("number " + text + " is out of range")
    return value


def _int(text: str) -> int:
    if len(text.lstrip("-")) > MAX_INT_DIGITS:
        raise _Reject("integer with more than %d digits" % MAX_INT_DIGITS)
    return int(text)


def _depth(text: str) -> int:
    """Deepest [ or { nesting outside strings. Linear, so every Python agrees."""
    depth = deepest = 0
    in_string, skip = False, -1
    for m in _SPECIAL.finditer(text):
        i, c = m.start(), m.group()
        if i == skip:
            continue
        if in_string:
            if c == "\\":
                skip = i + 1
            elif c == '"':
                in_string = False
        elif c == '"':
            in_string = True
        elif c in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif c in "]}":
            depth -= 1
    return deepest


def parse(data: bytes) -> Dict[str, Any]:
    if len(data) > MAX_BYTES:
        raise InputError("file is larger than %d bytes" % MAX_BYTES)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("file is not UTF-8")
    if _depth(text) > MAX_DEPTH:
        raise InputError("JSON is nested deeper than %d levels" % MAX_DEPTH)
    try:
        doc = json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_constant=_constant,
            parse_float=_float,
            parse_int=_int,
        )
    except _Reject as e:
        raise InputError(str(e))
    except json.JSONDecodeError:
        raise InputError("file is not valid JSON")
    if not isinstance(doc, dict):
        raise InputError("top level must be a JSON object")
    for key in sorted(doc):
        if key not in REQUIRED and key not in OPTIONAL:
            raise InputError("unknown key " + json.dumps(key))
    for key in REQUIRED:
        if key not in doc:
            raise InputError("missing key " + json.dumps(key))
    version = doc["fixtureVersion"]
    if type(version) is not int or version != 1:
        raise InputError("fixtureVersion must be 1")
    if not isinstance(doc["refs"], dict):
        raise InputError("refs must be a JSON object")
    return doc
