"""The five rules. evaluate() turns a loaded fixture into a Result."""
import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

ALGORITHMS = ("sha1", "sha256")
HEX_LENGTH = {"sha1": 40, "sha256": 64}
_HEX_ANY_CASE = re.compile(r"[0-9a-fA-F]*")


@dataclass
class Problem:
    code: str
    message: str


@dataclass
class Result:
    algorithm: Optional[str]
    source: Optional[str]
    refs: int
    problems: List[Problem] = field(default_factory=list)


def show(value: Any) -> str:
    """One-line ASCII form of any loaded JSON value."""
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def _is_algorithm(value: Any) -> bool:
    return isinstance(value, str) and value in ALGORITHMS


def _choices() -> str:
    return " or ".join(show(a) for a in ALGORITHMS)


def _ref_problem(object_id: Any, algorithm: Optional[str]) -> Optional[str]:
    if not isinstance(object_id, str):
        return "object ID must be a string, got " + show(object_id)
    if object_id == "":
        return "object ID is empty"
    if _HEX_ANY_CASE.fullmatch(object_id) is None:
        return "object ID has a character that is not hex"
    if object_id != object_id.lower():
        return "object ID has uppercase hex"
    if algorithm is not None and len(object_id) != HEX_LENGTH[algorithm]:
        return "object ID has %d characters, %s needs %d" % (
            len(object_id), algorithm, HEX_LENGTH[algorithm])
    return None


def evaluate(doc: Dict[str, Any]) -> Result:
    problems: List[Problem] = []

    def add(code: str, message: str) -> None:
        problems.append(Problem(code, message))

    version = doc["repositoryFormatVersion"]
    version_ok = type(version) is int and version in (0, 1)
    if not version_ok:
        add("repository-format-version",
            "repositoryFormatVersion must be the integer 0 or 1, got " + show(version))

    algorithm: Optional[str]
    source: Optional[str]
    if "objectFormat" not in doc:
        algorithm, source = "sha1", "default"
    elif _is_algorithm(doc["objectFormat"]):
        algorithm, source = doc["objectFormat"], "objectFormat"
    else:
        algorithm, source = None, None
        add("object-format",
            "objectFormat must be " + _choices() + ", got " + show(doc["objectFormat"]))

    if "compatObjectFormat" in doc:
        compat = doc["compatObjectFormat"]
        if not _is_algorithm(compat):
            add("compat-object-format",
                "compatObjectFormat must be " + _choices() + ", got " + show(compat))
        elif compat == algorithm:
            add("compat-same-format",
                "compatObjectFormat must differ from the object format " + show(algorithm))

    if version_ok and version == 0:
        found = [k for k in ("objectFormat", "compatObjectFormat") if k in doc]
        if found:
            add("extension-needs-v1",
                " and ".join(found) + (" needs" if len(found) == 1 else " need")
                + " repositoryFormatVersion 1, got 0")

    refs: Dict[str, Any] = doc["refs"]
    for name in sorted(refs):
        reason = _ref_problem(refs[name], algorithm)
        if reason is not None:
            add("ref-id", "ref " + show(name) + ": " + reason)

    if "github" in doc:
        github = doc["github"]
        if not isinstance(github, dict):
            add("github-shape", "github must be a JSON object, got " + show(github))
        else:
            extra = sorted(k for k in github if k != "hash_algorithm")
            if extra:
                add("github-shape",
                    "github has unexpected fields: " + ", ".join(show(k) for k in extra))
            if "hash_algorithm" not in github:
                add("github-shape", "github has no hash_algorithm field")
            else:
                value = github["hash_algorithm"]
                if not _is_algorithm(value):
                    add("github-hash-algorithm",
                        "github hash_algorithm must be " + _choices() + ", got " + show(value))
                elif algorithm is not None and value != algorithm:
                    add("github-mismatch",
                        "github hash_algorithm is " + show(value)
                        + " but the object format is " + show(algorithm))

    return Result(algorithm, source, len(refs), problems)
