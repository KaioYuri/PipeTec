"""Fail if the repository contains paths that must not be published.

Rules applied to every path:

1. At the repository root only the items in the allow list (`ALLOWED_ROOT_*`) are accepted.
2. At any depth, even inside an allowed folder, some names are forbidden (secrets, Terraform
   state and plans, keys, credential files, local drafts), and so is any name matching the
   optional local list of forbidden names kept outside version control
   (`info/forbidden-names` inside the git directory, one name or fnmatch pattern per line,
   `#` starts a comment).
3. Symbolic links and gitlinks (submodules, which point at code outside this repository) are
   rejected.

Uses only the standard library. Compatible with Python 3.12.

Usage:
    python .github/scripts/check_allowed_paths.py --tracked   # git ls-files (CI)
    python .github/scripts/check_allowed_paths.py --staged    # staging area (pre-commit)
    git ls-files -z | python .github/scripts/check_allowed_paths.py --stdin0
"""

from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

# Allowed root items: folders (any content, except forbidden names) and files.
ALLOWED_ROOT_DIRS: frozenset[str] = frozenset(
    {
        "src",
        "tests",
        "docs",
        ".github",
        ".githooks",
        "generator",
        "pipelines",
        "dbt",
        "infra",
        "evals",
        "notebooks",
        "demo",
    }
)
ALLOWED_ROOT_FILES: frozenset[str] = frozenset(
    {
        "pyproject.toml",
        "uv.lock",
        "Makefile",
        "Dockerfile",
        ".dockerignore",
        "databricks.yml",
        "README.md",
        "LICENSE",
        ".gitignore",
        ".gitattributes",
        ".env.example",
    }
)

# Names forbidden at any depth. Comparison ignores case, because Windows and macOS treat
# "Secrets.PEM" and "secrets.pem" as the same file.
FORBIDDEN_NAMES: frozenset[str] = frozenset(
    {".env", ".envrc", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials.json"}
)
FORBIDDEN_SEGMENTS: frozenset[str] = frozenset({".terraform"})
FORBIDDEN_NAME_PATTERNS: tuple[str, ...] = (
    "*.tfstate",
    "*.tfstate.*",
    "*.tfvars",  # "*.tfvars.example" does not match and stays allowed
    "*.tfplan",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.jks",
    "*.keystore",
)
FORBIDDEN_FULL_PATHS: frozenset[str] = frozenset({"docs/status.md"})
ENV_EXAMPLE = ".env.example"

NOT_ALLOWED_AT_ROOT = "not in the allowed list at the repository root"
SYMLINK_REASON = "symbolic link is not allowed"
SYMLINK_MODE = "120000"
GITLINK_REASON = "gitlink (submodule) is not allowed"
GITLINK_MODE = "160000"
REGULAR_MODE = "100644"


def normalize(path: str) -> str:
    """Use "/" as separator and drop a leading "./"."""
    normalized = path.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _forbidden_reason(
    segments: Sequence[str], normalized: str, extra_patterns: Sequence[str]
) -> str | None:
    """Reason a path is forbidden by name at any depth, or None."""
    if normalized.casefold() in FORBIDDEN_FULL_PATHS:
        return f"forbidden path ({normalized})"
    for segment in segments[:-1]:
        if segment.casefold() in FORBIDDEN_SEGMENTS:
            return f"forbidden folder ({segment}/)"
    for segment in segments:
        folded_segment = segment.casefold()
        for pattern in extra_patterns:
            if fnmatch.fnmatchcase(folded_segment, pattern.casefold()):
                return f"name matches the local forbidden-names list ({pattern})"
    name = segments[-1]
    folded = name.casefold()
    if folded == ENV_EXAMPLE:
        return None
    if folded in FORBIDDEN_NAMES or folded in FORBIDDEN_SEGMENTS:
        return f"forbidden name ({name})"
    if folded.startswith(".env."):
        return f"environment file not allowed ({name}); only {ENV_EXAMPLE} is accepted"
    for pattern in FORBIDDEN_NAME_PATTERNS:
        if fnmatch.fnmatchcase(folded, pattern):
            return f"forbidden name (pattern {pattern})"
    return None


def check_path(path: str, extra_patterns: Sequence[str] = ()) -> str | None:
    """Return the reason a path is forbidden, or None if it is allowed."""
    normalized = normalize(path)
    segments = [part for part in normalized.split("/") if part]
    if not segments or normalized.startswith("/") or ".." in segments:
        return "empty path, absolute path or path with '..'"
    reason = _forbidden_reason(segments, normalized, extra_patterns)
    if reason is not None:
        return reason
    top = segments[0]
    if len(segments) == 1:
        if top in ALLOWED_ROOT_FILES:
            return None
        return NOT_ALLOWED_AT_ROOT
    if top in ALLOWED_ROOT_DIRS:
        return None
    return NOT_ALLOWED_AT_ROOT


def load_local_patterns(file: Path) -> tuple[str, ...]:
    """Read the local list of forbidden names (outside version control), if it exists."""
    if not file.is_file():
        return ()
    patterns: list[str] = []
    for line in file.read_text(encoding="utf-8").splitlines():
        entry = line.strip()
        if entry and not entry.startswith("#"):
            patterns.append(entry)
    return tuple(patterns)


def find_violations(
    entries: Iterable[str | tuple[str, str]], extra_patterns: Sequence[str] = ()
) -> list[tuple[str, str]]:
    """List (path, reason) for each forbidden entry, in the order received.

    An entry is a path or a (path, git file mode) pair. Mode 120000 is a symbolic
    link and mode 160000 is a gitlink.
    """
    violations: list[tuple[str, str]] = []
    for entry in entries:
        path, mode = (entry, REGULAR_MODE) if isinstance(entry, str) else entry
        reason = check_path(path, extra_patterns)
        if reason is None and mode == SYMLINK_MODE:
            reason = SYMLINK_REASON
        elif reason is None and mode == GITLINK_MODE:
            reason = GITLINK_REASON
        if reason is not None:
            violations.append((path, reason))
    return violations


def _git(args: Sequence[str]) -> bytes:
    result = subprocess.run(  # noqa: S603 - fixed arguments, no external input
        ["git", *args],  # noqa: S607 - git comes from the PATH of the development environment
        check=True,
        capture_output=True,
    )
    return result.stdout


def _split_nul(data: bytes) -> list[str]:
    return [item for item in data.decode("utf-8").split("\0") if item]


def _tracked_entries() -> list[tuple[str, str]]:
    """(path, mode) of every tracked file, from `git ls-files -s -z`."""
    entries: list[tuple[str, str]] = []
    for record in _split_nul(_git(["ls-files", "-s", "-z"])):
        meta, _, path = record.partition("\t")
        entries.append((path, meta.split(" ", 1)[0]))
    return entries


def _staged_entries() -> list[tuple[str, str]]:
    """(path, new mode) of each staged addition or change (`git diff --cached --raw -z`)."""
    tokens = _split_nul(_git(["diff", "--cached", "--raw", "-z", "--diff-filter=ACMRT"]))
    entries: list[tuple[str, str]] = []
    index = 0
    while index < len(tokens):
        meta = tokens[index].lstrip(":").split(" ")
        # meta = [old mode, new mode, old sha, new sha, status]; copies and renames carry
        # two paths (source, destination) and the destination is the one that matters.
        paths = 2 if meta[4][:1] in {"R", "C"} else 1
        entries.append((tokens[index + paths], meta[1]))
        index += 1 + paths
    return entries


def _local_patterns() -> tuple[str, ...]:
    """Local forbidden-names list from the git directory; empty when absent or outside git."""
    try:
        location = _git(["rev-parse", "--git-path", "info/forbidden-names"])
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ()
    return load_local_patterns(Path(location.decode("utf-8").strip()))


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--tracked", action="store_true", help="tracked files (git ls-files)")
    group.add_argument("--staged", action="store_true", help="staged files (pre-commit)")
    group.add_argument(
        "--stdin0", action="store_true", help="NUL-separated paths read from standard input"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    entries: list[tuple[str, str]]
    if args.tracked:
        entries = _tracked_entries()
    elif args.staged:
        entries = _staged_entries()
    else:
        entries = [(item, REGULAR_MODE) for item in _split_nul(sys.stdin.buffer.read())]

    violations = find_violations(entries, _local_patterns())
    if violations:
        sys.stderr.write("Forbidden paths found:\n")
        for path, reason in violations:
            sys.stderr.write(f"  {path}: {reason}\n")
        sys.stderr.write(f"{len(violations)} of {len(entries)} path(s) violate the rules.\n")
        return 1
    sys.stdout.write(f"OK: {len(entries)} path(s) checked.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
