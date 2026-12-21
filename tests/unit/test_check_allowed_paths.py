"""Tests for the allowed-paths checker (.github/scripts/check_allowed_paths.py)."""

from __future__ import annotations

import importlib.util
import io
import shutil
import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol, cast

import pytest

pytestmark = pytest.mark.unit

_SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "check_allowed_paths.py"


class _Checker(Protocol):
    """The part of the script's interface used by these tests."""

    def check_path(self, path: str, extra_patterns: Sequence[str] = ()) -> str | None: ...

    def find_violations(
        self, entries: Iterable[str | tuple[str, str]], extra_patterns: Sequence[str] = ()
    ) -> list[tuple[str, str]]: ...

    def load_local_patterns(self, file: Path) -> tuple[str, ...]: ...

    def main(self, argv: Sequence[str] | None = None) -> int: ...


def _load() -> _Checker:
    spec = importlib.util.spec_from_file_location("check_allowed_paths", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast(_Checker, module)


checker = _load()

NOT_ALLOWED_AT_ROOT = "not in the allowed list at the repository root"


@pytest.mark.parametrize(
    "path",
    [
        "src/pipetec/config.py",
        "src/pipetec/id_rsa_notes.py",
        "docs/credentials.json.md",
        "tests/unit/test_config.py",
        "docs/risks.md",
        ".github/workflows/ci.yml",
        ".githooks/pre-commit",
        "infra/main.tf",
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
        "infra/.env.example",
        "infra/envs/dev/terraform.tfvars.example",
        "infra/dev.tfvars.example",
        "src\\pipetec\\logs.py",
    ],
)
def test_allowed(path: str) -> None:
    assert checker.check_path(path) is None


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".envrc",
        "terraform.tfstate",
        "terraform.tfstate.backup",
        "terraform.tfvars",
        "plan.tfplan",
        "server.pem",
        "id.key",
        "cert.p12",
        "cert.pfx",
        ".terraform/providers.json",
        "docs/status.md",
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        "release.jks",
        "app.keystore",
        "credentials.json",
    ],
)
def test_forbidden_at_root(path: str) -> None:
    assert checker.check_path(path) is not None


@pytest.mark.parametrize(
    "path",
    [
        "src/pipetec/.env",
        "infra/.envrc",
        "infra/envs/dev/terraform.tfstate",
        "infra/envs/dev/terraform.tfstate.backup",
        "infra/envs/dev/prod.tfvars",
        "infra/envs/dev/out.tfplan",
        "infra/.terraform/providers/x.json",
        "infra/envs/dev/.terraform/terraform.tfstate",
        "tests/certs/server.pem",
        "src/pipetec/private.KEY",
        "demo/cert.p12",
        "demo/cert.pfx",
        "docs/Status.md",
        "DOCS/STATUS.MD",
        "infra/.ssh/ID_RSA",
        "src/pipetec/id_ed25519",
        "demo/Credentials.JSON",
        "tests/fixtures/store.JKS",
        "src/app/release.keystore",
    ],
)
def test_forbidden_in_subfolder(path: str) -> None:
    assert checker.check_path(path) is not None


@pytest.mark.parametrize("path", [".env.local", ".env.production", "infra/.env.dev"])
def test_env_variants_forbidden(path: str) -> None:
    assert checker.check_path(path) is not None


@pytest.mark.parametrize("path", ["notes.txt", "notes/x.md", "scratch/a.py", "tmp/x", "NOTES.md"])
def test_outside_root_allowlist(path: str) -> None:
    assert checker.check_path(path) == NOT_ALLOWED_AT_ROOT


@pytest.mark.parametrize("path", ["", "/etc/passwd", "../x.py", "src/../x.py"])
def test_invalid_paths(path: str) -> None:
    assert checker.check_path(path) is not None


def test_find_violations_lists_each_forbidden_path() -> None:
    paths = ["src/a.py", "secrets.pem", "docs/status.md", "docs/ok.md", "x.txt"]
    found = [path for path, _ in checker.find_violations(paths)]
    assert found == ["secrets.pem", "docs/status.md", "x.txt"]


def test_find_violations_rejects_symlink_mode() -> None:
    entries = [("src/ok.py", "100644"), ("src/link", "120000"), ("src/run.sh", "100755")]
    assert checker.find_violations(entries) == [("src/link", "symbolic link is not allowed")]


def test_find_violations_rejects_gitlink_mode() -> None:
    entries = [("src/ok.py", "100644"), ("src/vendor", "160000")]
    assert checker.find_violations(entries) == [
        ("src/vendor", "gitlink (submodule) is not allowed")
    ]


def test_local_patterns_file(tmp_path: Path) -> None:
    file = tmp_path / "forbidden-names"
    file.write_text("# comment\n\nSecret-Notes.txt\n*.draft\n", encoding="utf-8")
    patterns = checker.load_local_patterns(file)
    assert patterns == ("Secret-Notes.txt", "*.draft")
    assert checker.check_path("docs/secret-notes.TXT") is None
    assert checker.check_path("docs/secret-notes.TXT", patterns) is not None
    assert checker.check_path("src/deep/er/a.draft", patterns) is not None
    assert checker.check_path("src/draft/a.py", patterns) is None
    assert checker.check_path("src/a.py", patterns) is None


def test_local_patterns_missing_file(tmp_path: Path) -> None:
    assert checker.load_local_patterns(tmp_path / "does-not-exist") == ()


def test_main_returns_error_for_forbidden_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b"src/a.py\0server.pem\0")))
    assert checker.main(["--stdin0"]) == 1
    assert "server.pem" in capsys.readouterr().err


# Tests that use a real git repository in a temporary folder.

requires_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def _git(repo: Path, *args: str, stdin: str | None = None) -> str:
    result = subprocess.run(  # noqa: S603 - fixed arguments, temporary repository
        ["git", "-C", str(repo), *args],  # noqa: S607 - git comes from the PATH
        check=True,
        capture_output=True,
        text=True,
        input=stdin,
    )
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "--quiet")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@requires_git
def test_staged_env_file_in_subfolder_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "src").mkdir()
    (repo / "src" / ".env").write_text("X=1\n", encoding="utf-8")
    _git(repo, "add", "-f", "src/.env")
    assert checker.main(["--staged"]) == 1
    assert "src/.env" in capsys.readouterr().err


@requires_git
def test_staged_symlink_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Stage a mode 120000 entry directly in the index, so the test does not depend on the
    # operating system being able to create symbolic links.
    blob = _git(repo, "hash-object", "-w", "--stdin", stdin="target.py")
    _git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},src/link")
    assert checker.main(["--staged"]) == 1
    assert "symbolic link is not allowed" in capsys.readouterr().err


@requires_git
def test_staged_gitlink_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # A mode 160000 entry is how git records a submodule; the commit id need not exist here.
    _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{'a' * 40},src/vendor")
    assert checker.main(["--staged"]) == 1
    assert "gitlink" in capsys.readouterr().err


@requires_git
def test_tracked_gitlink_fails(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{'a' * 40},src/vendor")
    _git(repo, "commit", "--quiet", "-m", "add gitlink")
    assert checker.main(["--tracked"]) == 1
    assert "gitlink" in capsys.readouterr().err


@requires_git
def test_staged_rename_to_forbidden_name_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("X = 1\n", encoding="utf-8")
    _git(repo, "add", "src/a.py")
    _git(repo, "commit", "--quiet", "-m", "add a")
    _git(repo, "mv", "src/a.py", "src/id_rsa")
    assert "R" in _git(repo, "diff", "--cached", "--name-status").split("\t")[0]
    assert checker.main(["--staged"]) == 1
    assert "src/id_rsa" in capsys.readouterr().err


@requires_git
@pytest.mark.parametrize("name", ["id_ed25519", "release.jks", "app.keystore", "credentials.json"])
def test_staged_new_credential_names_fail(repo: Path, name: str) -> None:
    (repo / "src").mkdir()
    (repo / "src" / name).write_text("x\n", encoding="utf-8")
    _git(repo, "add", f"src/{name}")
    assert checker.main(["--staged"]) == 1


@requires_git
def test_staged_allowed_file_passes(repo: Path) -> None:
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("X = 1\n", encoding="utf-8")
    _git(repo, "add", "src/a.py")
    assert checker.main(["--staged"]) == 0


@requires_git
def test_tracked_allowed_file_passes(repo: Path) -> None:
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("X = 1\n", encoding="utf-8")
    _git(repo, "add", "src/a.py")
    _git(repo, "commit", "--quiet", "-m", "add a")
    assert checker.main(["--tracked"]) == 0


@requires_git
def test_tracked_uses_local_forbidden_names_file(repo: Path) -> None:
    (repo / "src").mkdir()
    (repo / "src" / "scratch.draft").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "src/scratch.draft")
    _git(repo, "commit", "--quiet", "-m", "add draft")
    assert checker.main(["--tracked"]) == 0
    info = repo / ".git" / "info"
    info.mkdir(exist_ok=True)
    (info / "forbidden-names").write_text("*.draft\n", encoding="utf-8")
    assert checker.main(["--tracked"]) == 1
