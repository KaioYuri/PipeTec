"""Testes do verificador de caminhos permitidos (.github/scripts/check_allowed_paths.py)."""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = pytest.mark.unit

_SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "check_allowed_paths.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_allowed_paths", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load()


@pytest.mark.parametrize(
    "path",
    [
        "src/pipetec/config.py",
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
        "src\\pipetec\\logs.py",
    ],
)
def test_allowed(path: str) -> None:
    assert checker.check_path(path) is None


@pytest.mark.parametrize(
    "path",
    [
        "CLAUDE.md",
        "CLAUDE.local.md",
        "AGENTS.md",
        ".mcp.json",
        ".claude.json",
        ".env",
        "prompt-pipetec.md",
        "terraform.tfstate",
        "terraform.tfstate.backup",
        ".claude/settings.json",
        "docs/status.md",
    ],
)
def test_forbidden_at_root(path: str) -> None:
    assert checker.check_path(path) is not None


@pytest.mark.parametrize(
    "path",
    [
        "docs/CLAUDE.md",
        "src/pipetec/AGENTS.md",
        "infra/.mcp.json",
        "tests/.claude.json",
        "infra/envs/dev/terraform.tfstate",
        "infra/envs/dev/terraform.tfstate.backup",
        "src/.claude/agents/x.md",
        "docs/prompt-extra.md",
        "src/pipetec/.env",
        "docs/Status.md",
        "docs/claude.md",
    ],
)
def test_forbidden_in_subfolder(path: str) -> None:
    assert checker.check_path(path) is not None


@pytest.mark.parametrize("path", [".env.local", ".env.production", "infra/.env.dev"])
def test_env_variants_forbidden(path: str) -> None:
    assert checker.check_path(path) is not None


@pytest.mark.parametrize("path", ["notes.txt", "pipetec-agentes/x.md", "scratch/a.py", "tmp/x"])
def test_outside_root_allowlist(path: str) -> None:
    assert checker.check_path(path) == "fora da lista de permitidos na raiz"


@pytest.mark.parametrize("path", ["", "/etc/passwd", "../x.py", "src/../x.py"])
def test_invalid_paths(path: str) -> None:
    assert checker.check_path(path) is not None


def test_find_violations_lists_each_forbidden_path() -> None:
    paths = ["src/a.py", "CLAUDE.md", "docs/status.md", "docs/ok.md", "x.txt"]
    found = [path for path, _ in checker.find_violations(paths)]
    assert found == ["CLAUDE.md", "docs/status.md", "x.txt"]


def test_main_returns_error_for_forbidden_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b"src/a.py\0CLAUDE.md\0")))
    assert checker.main(["--stdin0"]) == 1
    assert "CLAUDE.md" in capsys.readouterr().err
