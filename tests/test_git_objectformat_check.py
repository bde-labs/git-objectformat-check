"""Offline tests. They pass a dict-backed reader to cli.main and write no file."""
import io
import json
import os
import unittest
from typing import Any, Dict, List, Tuple

from git_objectformat_check.cli import USAGE, main

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(os.path.dirname(HERE), "samples")
S1 = "86f7e437faa5a7fce15d1ddcb9eaeaea377667b8"
S256 = "0d6e4079e36703ebd37c00722f5891d28b0e2811dc114b129215123adcce3605"


def sample(name: str) -> bytes:
    with open(os.path.join(SAMPLES, name), "rb") as f:
        return f.read()


def run(argv: List[str], files: Dict[str, Any]) -> Tuple[int, str, str]:
    def reader(path: str) -> bytes:
        if path not in files:
            raise FileNotFoundError(path)
        value = files[path]
        if isinstance(value, BaseException):
            raise value
        return value

    out, err = io.StringIO(), io.StringIO()
    code = main(argv, out, err, reader)
    return code, out.getvalue(), err.getvalue()


def fixture(**fields: Any) -> Dict[str, Any]:
    doc: Dict[str, Any] = {"fixtureVersion": 1, "repositoryFormatVersion": 1, "refs": {}}
    for key, value in fields.items():
        if value is ...:
            doc.pop(key, None)
        else:
            doc[key] = value
    return doc


def check(doc: Any) -> Tuple[int, Dict[str, Any]]:
    code, out, err = run(["--json", "f.json"], {"f.json": json.dumps(doc).encode()})
    if code == 2:
        raise AssertionError("input error: " + err)
    return code, json.loads(out)


def codes(doc: Any) -> List[str]:
    return [p["code"] for p in check(doc)[1]["problems"]]


def messages(doc: Any) -> List[str]:
    return [p["code"] + ": " + p["message"] for p in check(doc)[1]["problems"]]


class FixtureTests(unittest.TestCase):
    def input_error(self, data: bytes, message: str) -> None:
        code, out, err = run(["f.json"], {"f.json": data})
        self.assertEqual((code, out), (2, ""), err)
        self.assertEqual(err, "error: " + message + "\n" + USAGE + "\n")

    def test_invalid_utf8_and_json(self) -> None:
        self.input_error(b"\xff{}", "file is not UTF-8")
        for data in (b"", b" ", b'{\n  "refs": {},\n}', b"[1,]", b"\xef\xbb\xbf{}", b"{} {}",
                     b"{'refs': {}}", b'{"a": tru}', b'"a\nb"', b'"\\x"', b"// x\n{}"):
            self.input_error(data, "file is not valid JSON")

    def test_strict_json_values(self) -> None:
        self.input_error(b'{"refs": {}, "refs": {}}', 'duplicate key "refs" in a JSON object')
        self.input_error(b'{"refs": {"a": "1", "a": "2"}}', 'duplicate key "a" in a JSON object')
        self.input_error(b'{"x": NaN}', "NaN is not allowed")
        self.input_error(b'{"x": Infinity}', "Infinity is not allowed")
        self.input_error(b'{"x": -Infinity}', "-Infinity is not allowed")
        self.input_error(b'{"x": 1e400}', "number 1e400 is out of range")
        self.input_error(b'{"x": -123456789012345678901}', "integer with more than 20 digits")
        self.input_error(b'{"x": 123456789012345678901}', "integer with more than 20 digits")
        deep = "JSON is nested deeper than 100 levels"
        self.input_error(b"[" * 200000 + b"]" * 200000, deep)
        self.input_error(b"[" * 101, deep)
        self.input_error(json.dumps(fixture(refs={"a": [[[[]]]]})).encode()[:-1] + b"{" * 100, deep)
        for depth, code in ((99, 1), (100, 2)):
            nested = json.loads("[" * depth + "]" * depth)
            data = json.dumps(fixture(repositoryFormatVersion=nested)).encode()
            got, out, err = run(["f"], {"f": data})
            self.assertEqual(got, code, depth)
            self.assertEqual(err, "" if code == 1 else "error: " + deep + "\n" + USAGE + "\n")
        text = '["[[{{", "\\\\[", "\\"{[", {"a\\\\": ' + "[" * 98 + "]" * 98 + "}]"
        self.assertEqual(json.loads(text)[1], "\\[")
        self.input_error(text.encode(), "top level must be a JSON object")
        self.input_error(text.replace("[" * 98, "[" * 99).replace("]" * 98, "]" * 99).encode(), deep)

    def test_top_level_shape(self) -> None:
        def doc(**fields: Any) -> bytes:
            return json.dumps(fixture(**fields)).encode()

        self.input_error(b"[]", "top level must be a JSON object")
        self.input_error(b'"x"', "top level must be a JSON object")
        self.input_error(doc(zeta=1, extensions={}), 'unknown key "extensions"')
        self.input_error(doc(objectformat="sha1"), 'unknown key "objectformat"')
        self.input_error(doc(x=1), 'unknown key "x"')
        for key in ("fixtureVersion", "repositoryFormatVersion", "refs"):
            self.input_error(doc(**{key: ...}), "missing key " + json.dumps(key))
        for bad in (2, 0, True, 1.0, "1", None):
            self.input_error(doc(fixtureVersion=bad), "fixtureVersion must be 1")
        for bad in ([], None, "refs/heads/main", 1):
            self.input_error(doc(refs=bad), "refs must be a JSON object")

    def test_file_errors(self) -> None:
        code, out, err = run(["missing.json"], {})
        self.assertEqual((code, out, err), (2, "", 'error: "missing.json": no such file\n' + USAGE + "\n"))
        code, out, err = run(["d"], {"d": IsADirectoryError("d")})
        self.assertEqual((code, err), (2, 'error: "d": is a directory\n' + USAGE + "\n"))
        code, out, err = run(["p"], {"p": PermissionError("p")})
        self.assertEqual((code, err), (2, 'error: "p": cannot read (PermissionError)\n' + USAGE + "\n"))
        self.input_error(b" " * (4 * 1024 * 1024 + 1), "file is larger than 4194304 bytes")
        code, out, err = run(["f"], {"f": json.dumps(fixture()).encode() + b" " * (4 * 1024 * 1024)})
        self.assertEqual(code, 2)
        if os.path.exists("/dev/zero"):
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(main(["/dev/zero"], out, err), 2)
            self.assertEqual(err.getvalue(), "error: file is larger than 4194304 bytes\n" + USAGE + "\n")
        body = json.dumps(fixture()).encode()
        code, out, err = run(["f"], {"f": b" " * (4 * 1024 * 1024 - len(body)) + body})
        self.assertEqual((code, err), (0, ""))


class RuleTests(unittest.TestCase):
    def test_sample_ok_exit_0(self) -> None:
        code, out, err = run(["s.json"], {"s.json": sample("sha256-ok.json")})
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "algorithm: sha256 (objectFormat)\nrefs: 4\nresult: ok\n")

    def test_default_sha1(self) -> None:
        for version in (0, 1):
            code, result = check(fixture(repositoryFormatVersion=version, refs={"HEAD": S1}))
            self.assertEqual(code, 0)
            self.assertEqual(result, {"algorithm": "sha1", "ok": True, "problems": [],
                                      "refs": 1, "source": "default"})
        code, result = check(fixture(refs={"refs/heads/main": S256}))
        self.assertEqual(code, 1)
        self.assertEqual(result["algorithm"], "sha1")
        self.assertEqual(messages(fixture(refs={"refs/heads/main": S256})),
                         ['ref-id: ref "refs/heads/main": object ID has 64 characters, sha1 needs 40'])
        self.assertEqual(check(fixture(objectFormat="sha1", refs={"x": S1}))[1]["source"], "objectFormat")

    def test_repository_format_version(self) -> None:
        for bad, shown in ((2, "2"), (-1, "-1"), (True, "true"), (False, "false"), ("1", '"1"'),
                           (1.0, "1.0"), (None, "null"), ([1], "[1]")):
            self.assertEqual(messages(fixture(repositoryFormatVersion=bad)),
                             ["repository-format-version: repositoryFormatVersion must be the "
                              "integer 0 or 1, got " + shown])
        self.assertEqual(codes(fixture(repositoryFormatVersion="0", objectFormat="sha256")),
                         ["repository-format-version"])
        self.assertEqual(codes(fixture(repositoryFormatVersion=False, objectFormat="sha256")),
                         ["repository-format-version"])
        self.assertEqual(messages(fixture(repositoryFormatVersion=-12345678901234567890)),
                         ["repository-format-version: repositoryFormatVersion must be the "
                          "integer 0 or 1, got -12345678901234567890"])
        self.assertEqual(codes(fixture(repositoryFormatVersion=1, objectFormat="sha256")), [])

    def test_object_format_values(self) -> None:
        for bad, shown in (("SHA256", '"SHA256"'), ("sha-256", '"sha-256"'), ("", '""'),
                           ("sha256 ", '"sha256 "'), (None, "null"), (256, "256"),
                           (["sha256"], '["sha256"]'), ({"x": 1}, '{"x": 1}'),
                           ({"b": [1, {"d": 0, "c": 1}], "a": None}, '{"a": null, "b": [1, {"c": 1, "d": 0}]}')):
            code, result = check(fixture(objectFormat=bad, refs={"a": S1, "b": S256}))
            self.assertEqual(code, 1)
            self.assertEqual((result["algorithm"], result["source"]), (None, None))
            self.assertEqual([p["code"] + ": " + p["message"] for p in result["problems"]],
                             ['object-format: objectFormat must be "sha1" or "sha256", got ' + shown])
        self.assertEqual(messages(fixture(objectFormat="md5", refs={"a": S1.upper()})),
                         ['object-format: objectFormat must be "sha1" or "sha256", got "md5"',
                          'ref-id: ref "a": object ID has uppercase hex'])

    def test_extension_needs_v1(self) -> None:
        def v0(**fields: Any) -> List[str]:
            return messages(fixture(repositoryFormatVersion=0, **fields))

        need = "extension-needs-v1: "
        self.assertEqual(v0(objectFormat="sha256"),
                         [need + "objectFormat needs repositoryFormatVersion 1, got 0"])
        self.assertEqual(v0(objectFormat="sha1"),
                         [need + "objectFormat needs repositoryFormatVersion 1, got 0"])
        self.assertEqual(v0(compatObjectFormat="sha256"),
                         [need + "compatObjectFormat needs repositoryFormatVersion 1, got 0"])
        self.assertEqual(v0(objectFormat="sha256", compatObjectFormat="sha1"),
                         [need + "objectFormat and compatObjectFormat need repositoryFormatVersion 1, got 0"])
        self.assertEqual(codes(fixture(repositoryFormatVersion=0, objectFormat=None)),
                         ["object-format", "extension-needs-v1"])
        self.assertEqual(codes(fixture(objectFormat="sha256", compatObjectFormat="sha1")), [])
        self.assertEqual(codes(fixture(compatObjectFormat="sha256")), [])

    def test_compat_rules(self) -> None:
        for bad, shown in (("SHA1", '"SHA1"'), ("md5", '"md5"'), (None, "null"), (1, "1")):
            self.assertEqual(messages(fixture(objectFormat="sha256", compatObjectFormat=bad)),
                             ['compat-object-format: compatObjectFormat must be "sha1" or "sha256", '
                              "got " + shown])
        same = "compat-same-format: compatObjectFormat must differ from the object format "
        self.assertEqual(messages(fixture(objectFormat="sha256", compatObjectFormat="sha256")),
                         [same + '"sha256"'])
        self.assertEqual(messages(fixture(compatObjectFormat="sha1")), [same + '"sha1"'])
        self.assertEqual(codes(fixture(objectFormat="x", compatObjectFormat="sha1")), ["object-format"])
        self.assertEqual(codes(fixture(objectFormat="x", compatObjectFormat="y")),
                         ["object-format", "compat-object-format"])

    def test_ref_ids(self) -> None:
        refs = {
            "z": S1,
            "a-null": None,
            "b-number": 40,
            "c-object": {"id": S1},
            "d-empty": "",
            "e-g": "g" + S1[1:],
            "f-space": S1[:39] + " ",
            "g-newline": S1 + "\n",
            "h-arabic-digit": "\u0663" + S1[1:],
            "i-fullwidth": "\uff41" + S1[1:],
            "j-upper": S1[:39] + "A",
            "k-short": S1[:39],
            "l-long": S1 + "0",
            "m-zero": "0" * 40,
            "n-prefix": "0x" + S1[2:],
        }
        prefix = "ref-id: ref "
        self.assertEqual(messages(fixture(refs=refs)), [
            prefix + '"a-null": object ID must be a string, got null',
            prefix + '"b-number": object ID must be a string, got 40',
            prefix + '"c-object": object ID must be a string, got {"id": "' + S1 + '"}',
            prefix + '"d-empty": object ID is empty',
            prefix + '"e-g": object ID has a character that is not hex',
            prefix + '"f-space": object ID has a character that is not hex',
            prefix + '"g-newline": object ID has a character that is not hex',
            prefix + '"h-arabic-digit": object ID has a character that is not hex',
            prefix + '"i-fullwidth": object ID has a character that is not hex',
            prefix + '"j-upper": object ID has uppercase hex',
            prefix + '"k-short": object ID has 39 characters, sha1 needs 40',
            prefix + '"l-long": object ID has 41 characters, sha1 needs 40',
            prefix + '"n-prefix": object ID has a character that is not hex',
        ])
        self.assertEqual(messages(fixture(objectFormat="sha256",
                                          refs={"a": S1, "b": S256, "c": "0" * 64})),
                         ['ref-id: ref "a": object ID has 40 characters, sha256 needs 64'])
        self.assertEqual(check(fixture(refs={}))[1]["refs"], 0)
        self.assertEqual(check(fixture(refs=refs))[1]["refs"], 15)

    def test_github_object(self) -> None:
        def gh(github: Any, **fields: Any) -> List[str]:
            return messages(fixture(github=github, **fields))

        for bad, shown in (("sha256", '"sha256"'), (["sha256"], '["sha256"]'), (None, "null")):
            self.assertEqual(gh(bad), ["github-shape: github must be a JSON object, got " + shown])
        self.assertEqual(gh({}), ["github-shape: github has no hash_algorithm field"])
        self.assertEqual(gh({"z": 1, "hash_algorithm": "sha1", "a": 2}),
                         ['github-shape: github has unexpected fields: "a", "z"'])
        self.assertEqual(gh({"hashAlgorithm": "sha1"}),
                         ['github-shape: github has unexpected fields: "hashAlgorithm"',
                          "github-shape: github has no hash_algorithm field"])
        for bad, shown in (("SHA256", '"SHA256"'), (None, "null"), (1, "1")):
            self.assertEqual(gh({"hash_algorithm": bad}),
                             ['github-hash-algorithm: github hash_algorithm must be "sha1" or '
                              '"sha256", got ' + shown])
        self.assertEqual(gh({"hash_algorithm": "sha256"}),
                         ['github-mismatch: github hash_algorithm is "sha256" but the object '
                          'format is "sha1"'])
        self.assertEqual(gh({"hash_algorithm": "sha1"}, objectFormat="sha256"),
                         ['github-mismatch: github hash_algorithm is "sha1" but the object '
                          'format is "sha256"'])
        self.assertEqual(gh({"hash_algorithm": "sha1"}), [])
        self.assertEqual(gh({"hash_algorithm": "sha256"}, objectFormat="sha256"), [])
        self.assertEqual(codes(fixture(objectFormat="x", github={"hash_algorithm": "sha1"})),
                         ["object-format"])

    def test_problem_order(self) -> None:
        doc = fixture(repositoryFormatVersion=0, objectFormat="sha256", compatObjectFormat="sha256",
                      refs={"b": S1, "a": "X"}, github={"hash_algorithm": "sha1", "x": 1})
        self.assertEqual(codes(doc), ["compat-same-format", "extension-needs-v1", "ref-id", "ref-id",
                                      "github-shape", "github-mismatch"])
        self.assertEqual(messages(doc)[2:4], [
            'ref-id: ref "a": object ID has a character that is not hex',
            'ref-id: ref "b": object ID has 40 characters, sha256 needs 64'])
        doc = fixture(repositoryFormatVersion=7, objectFormat=1, compatObjectFormat=2,
                      refs={"a": 3}, github=4)
        self.assertEqual(codes(doc), ["repository-format-version", "object-format",
                                      "compat-object-format", "ref-id", "github-shape"])


class CliTests(unittest.TestCase):
    MIXED_TEXT = (
        "algorithm: sha1 (objectFormat)\n"
        "refs: 3\n"
        'problem: compat-same-format: compatObjectFormat must differ from the object format "sha1"\n'
        "problem: extension-needs-v1: objectFormat and compatObjectFormat need "
        "repositoryFormatVersion 1, got 0\n"
        'problem: ref-id: ref "refs/heads/next": object ID has 64 characters, sha1 needs 40\n'
        'problem: ref-id: ref "refs/tags/v1": object ID has uppercase hex\n'
        'problem: github-shape: github has unexpected fields: "default_branch"\n'
        'problem: github-mismatch: github hash_algorithm is "sha256" but the object format is "sha1"\n'
        "result: 6 problems\n"
    )

    def test_samples_text_output(self) -> None:
        code, out, err = run(["m.json"], {"m.json": sample("mixed-up.json")})
        self.assertEqual((code, out, err), (1, self.MIXED_TEXT, ""))
        code, out, err = run(["f"], {"f": json.dumps(fixture(objectFormat="x")).encode()})
        self.assertEqual((code, out), (1, "algorithm: unknown\nrefs: 0\nproblem: object-format: "
                                          'objectFormat must be "sha1" or "sha256", got "x"\n'
                                          "result: 1 problem\n"))

    def test_json_output(self) -> None:
        code, out, err = run(["--json", "s.json"], {"s.json": sample("sha256-ok.json")})
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, '{"algorithm": "sha256", "ok": true, "problems": [], "refs": 4, '
                              '"source": "objectFormat"}\n')
        code, out, err = run(["m.json", "--json"], {"m.json": sample("mixed-up.json")})
        self.assertEqual((code, err), (1, ""))
        result = json.loads(out)
        self.assertEqual(sorted(result), ["algorithm", "ok", "problems", "refs", "source"])
        self.assertEqual((result["algorithm"], result["source"], result["refs"], result["ok"]),
                         ("sha1", "objectFormat", 3, False))
        text = ["problem: %s: %s" % (p["code"], p["message"]) for p in result["problems"]]
        self.assertEqual(text, self.MIXED_TEXT.splitlines()[2:-1])
        code, out, err = run(["--json", "f"], {"f": json.dumps(fixture(objectFormat=None)).encode()})
        self.assertEqual((code, json.loads(out)["algorithm"], json.loads(out)["source"]), (1, None, None))

    def test_text_escapes_values(self) -> None:
        refs = {"refs/heads/\u00e9\n\x1b\"\\": "Z", "refs/heads/\ud800": None}
        data = json.dumps(fixture(objectFormat="sha\u2011256\t", refs=refs)).encode()
        for argv in (["f"], ["--json", "f"]):
            code, out, err = run(argv, {"f": data})
            self.assertEqual((code, err), (1, ""))
            out.encode("ascii")
            self.assertNotIn("\x1b", out)
            self.assertEqual(out.count("\n"), 6 if argv == ["f"] else 1)
        code, out, err = run(["f"], {"f": data})
        self.assertIn('got "sha\\u2011256\\t"', out)
        self.assertIn("ref " + json.dumps("refs/heads/\u00e9\n\x1b\"\\") + ": object ID has a character", out)
        self.assertIn('ref "refs/heads/\\u00e9\\n\\', out)
        self.assertIn('ref "refs/heads/\\ud800": object ID must be a string, got null', out)

    def test_usage_errors_exit_2(self) -> None:
        files = {"a": json.dumps(fixture()).encode(), "b": b"{}", "-x.json": json.dumps(fixture()).encode()}
        for argv, message in (([], "give exactly one FILE, got 0"),
                              (["--json"], "give exactly one FILE, got 0"),
                              (["a", "b"], "give exactly one FILE, got 2"),
                              (["--yaml", "a"], 'unknown option "--yaml"'),
                              (["-", "a"], 'unknown option "-"'),
                              (["-x.json"], 'unknown option "-x.json"'),
                              (["--", "a", "b"], "give exactly one FILE, got 2")):
            code, out, err = run(argv, files)
            self.assertEqual((code, out, err), (2, "", "error: " + message + "\n" + USAGE + "\n"), argv)
        self.assertEqual(run(["--", "-x.json"], files)[:2], (0, "algorithm: sha1 (default)\nrefs: 0\nresult: ok\n"))
        self.assertEqual(run(["--json", "--", "--json"], {"--json": files["a"]})[0], 0)

    def test_help_exit_0(self) -> None:
        for argv in (["-h"], ["--help"], ["--json", "--help", "extra", "files"]):
            code, out, err = run(argv, {})
            self.assertEqual((code, err), (0, ""))
            self.assertTrue(out.startswith(USAGE + "\n\n"))
            self.assertIn("Exit status: 0 no problems, 1 problems found, 2 usage or input error.", out)


if __name__ == "__main__":
    unittest.main()
