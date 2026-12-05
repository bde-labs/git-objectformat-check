"""Command line: python3 -B -m git_objectformat_check [--json] FILE"""
import json
from typing import Callable, List, TextIO, Tuple

from .fixture import MAX_BYTES, InputError, parse
from .rules import Result, evaluate, show

USAGE = "usage: git-objectformat-check [--json] FILE"
HELP = """\
usage: git-objectformat-check [--json] FILE

Check one saved JSON fixture: Git repositoryFormatVersion, objectFormat,
compatObjectFormat, ref object IDs and an optional GitHub hash-algorithm
object. Runs no git and uses no network.

  --json      print one JSON object instead of text
  -h, --help  show this help

Exit status: 0 no problems, 1 problems found, 2 usage or input error.
"""
Reader = Callable[[str], bytes]


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read(MAX_BYTES + 1)


def _parse_args(argv: List[str]) -> Tuple[bool, bool, str]:
    as_json, files = False, []
    for i, a in enumerate(argv):
        if a in ("-h", "--help"):
            return False, True, ""
        if a == "--json":
            as_json = True
        elif a == "--":
            files.extend(argv[i + 1:])
            break
        elif a.startswith("-"):
            raise InputError("unknown option " + show(a))
        else:
            files.append(a)
    if len(files) != 1:
        raise InputError("give exactly one FILE, got %d" % len(files))
    return as_json, False, files[0]


def _load(path: str, reader: Reader) -> bytes:
    try:
        return reader(path)
    except FileNotFoundError:
        raise InputError(show(path) + ": no such file")
    except IsADirectoryError:
        raise InputError(show(path) + ": is a directory")
    except OSError as e:
        raise InputError(show(path) + ": cannot read (" + type(e).__name__ + ")")


def _text(result: Result) -> str:
    if result.algorithm is None:
        lines = ["algorithm: unknown"]
    else:
        lines = ["algorithm: %s (%s)" % (result.algorithm, result.source)]
    lines.append("refs: %d" % result.refs)
    for p in result.problems:
        lines.append("problem: %s: %s" % (p.code, p.message))
    n = len(result.problems)
    if n == 0:
        lines.append("result: ok")
    else:
        lines.append("result: %d problem%s" % (n, "" if n == 1 else "s"))
    return "\n".join(lines) + "\n"


def _json(result: Result) -> str:
    out = {
        "algorithm": result.algorithm,
        "source": result.source,
        "refs": result.refs,
        "problems": [{"code": p.code, "message": p.message} for p in result.problems],
        "ok": not result.problems,
    }
    return json.dumps(out, ensure_ascii=True, sort_keys=True) + "\n"


def main(argv: List[str], stdout: TextIO, stderr: TextIO, reader: Reader = _read) -> int:
    try:
        as_json, want_help, path = _parse_args(argv)
        if want_help:
            stdout.write(HELP)
            return 0
        doc = parse(_load(path, reader))
    except InputError as e:
        stderr.write("error: " + str(e) + "\n" + USAGE + "\n")
        return 2
    result = evaluate(doc)
    stdout.write(_json(result) if as_json else _text(result))
    return 1 if result.problems else 0
