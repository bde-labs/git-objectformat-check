# git-objectformat-check

[![Checks](https://github.com/bde-labs/git-objectformat-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/git-objectformat-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

Git repositories can use SHA-256 object IDs (64 hex characters) instead of
SHA-1 (40 hex characters). A tool that assumes every Git ID has 40 characters
mis-reads a SHA-256 repository.

`git-objectformat-check` reads one saved JSON fixture and reports whether the
hash algorithm, the repository format version, the ref object IDs and an
optional GitHub hash-algorithm object agree. It runs no `git`, uses no network
and writes no file. It needs Python 3.9 or newer and only the standard library.

## Run

```
python3 -B -m git_objectformat_check [--json] FILE
```

- `--json` prints one JSON object instead of text.
- `-h`, `--help` prints help.
- A FILE name that starts with `-` goes after `--`.

Exit status: `0` no problems, `1` problems found, `2` usage or input error
(an `error:` line and the usage line on stderr, nothing on stdout).

## Output

Text, for `samples/mixed-up.json`:

```
algorithm: sha1 (objectFormat)
refs: 3
problem: compat-same-format: compatObjectFormat must differ from the object format "sha1"
problem: extension-needs-v1: objectFormat and compatObjectFormat need repositoryFormatVersion 1, got 0
problem: ref-id: ref "refs/heads/next": object ID has 64 characters, sha1 needs 40
problem: ref-id: ref "refs/tags/v1": object ID has uppercase hex
problem: github-shape: github has unexpected fields: "default_branch"
problem: github-mismatch: github hash_algorithm is "sha256" but the object format is "sha1"
result: 6 problems
```

The `algorithm` line is `sha1 (default)` when `objectFormat` is not set,
`<name> (objectFormat)` when it is set to a valid value, and `unknown` when it
is set to anything else. JSON output has the keys `algorithm`, `source`
(`objectFormat`, `default` or null), `refs` (the number of refs), `problems`
(a list of `code` and `message`) and `ok`. Every value from the fixture is
printed in JSON form with non-ASCII and control characters escaped, so the
output is always ASCII.

## Rules

1. `repositoryFormatVersion` is the integer `0` or `1`. Anything else is
   `repository-format-version`.
2. The algorithm is `sha1` when `objectFormat` is not set. When it is set, it
   must be exactly `sha1` or `sha256` (lowercase), or it is `object-format`
   and the algorithm is unknown.
3. `compatObjectFormat`, when set, must be exactly `sha1` or `sha256`
   (`compat-object-format`) and must differ from the algorithm
   (`compat-same-format`). The checker tests only this value rule. Git's own
   documentation says this extension is incomplete.
4. When `objectFormat` or `compatObjectFormat` is set (with any value),
   `repositoryFormatVersion` must be `1` (`extension-needs-v1`).
5. Every ref object ID is a string of lowercase hex digits `0-9a-f`: 40
   characters for `sha1`, 64 for `sha256` (`ref-id`). When the algorithm is
   unknown, the length is not tested. Refs are reported in name order.
6. `github`, when present, is a JSON object with exactly one field,
   `hash_algorithm` (`github-shape`), whose value is exactly `sha1` or `sha256`
   (`github-hash-algorithm`) and equals the algorithm (`github-mismatch`).
   This is stricter than GitHub's published schema, which does not forbid
   extra fields: save only that one field.

Sources: Git `Documentation/config/extensions.adoc` and
`Documentation/technical/hash-function-transition.adoc` (section "Object
names") at Git commit `566b6997dd4710b625c0882cf10a7443bf52d183`, and the
GitHub REST schema `repository-hash-algorithm` for
`GET /repos/{owner}/{repo}/hash-algorithm`.

## Fixture format (version 1)

A UTF-8 JSON object of at most 4,194,304 bytes:

```
{
  "fixtureVersion": 1,
  "repositoryFormatVersion": 1,
  "objectFormat": "sha256",
  "compatObjectFormat": "sha1",
  "refs": {"refs/heads/main": "<object ID>"},
  "github": {"hash_algorithm": "sha256"}
}
```

`fixtureVersion` (exactly `1`), `repositoryFormatVersion` and `refs` (an
object of ref name to object ID) are required. `objectFormat`,
`compatObjectFormat` and `github` are optional; a key that is present counts
as set, even with a `null` value. Any other key, a duplicate key, `NaN` or
`Infinity`, a number out of range, an integer with more than 20 digits, or
`[` and `{` nested more than 100 levels deep is an input error (exit 2). Ref
names are not tested.

Out of scope: loose-object and pack layout, commit contents, compatibility
lookups, and changing a repository's algorithm.

## Samples and check

`samples/sha256-ok.json` passes (exit 0). `samples/mixed-up.json` has six
problems (exit 1). Both are invented. `bash check` runs the unit tests and
the CLI on both samples. It needs no network and no `git`, and writes no file.

## Quickstart

Run directly with `uvx` or install with `pipx` / `pip` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own fixture JSON
uvx --from git+https://github.com/bde-labs/git-objectformat-check git-objectformat-check path/to/fixture.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/git-objectformat-check
git-objectformat-check path/to/fixture.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/git-objectformat-check.git && cd git-objectformat-check
python3 -B -m git_objectformat_check samples/sha256-ok.json
```

## Contributing

Bug reports, sanitized edge-case fixtures, and rule ideas are welcome. Open an [issue](https://github.com/bde-labs/git-objectformat-check/issues) or start a [discussion](https://github.com/bde-labs/git-objectformat-check/discussions). Run `bash check` from the repository root to verify all tests offline.
