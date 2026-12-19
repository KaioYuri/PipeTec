"""Falha se o repositório contém caminhos que não deveriam ser publicados.

Duas regras, aplicadas a cada caminho:

1. Na raiz só entram os itens da lista de permitidos (`ALLOWED_ROOT`).
2. Em qualquer profundidade, mesmo dentro de pasta permitida, certos nomes são proibidos
   (arquivos de agentes, segredos, state do Terraform, rascunhos locais).

Usa só a biblioteca padrão. Compatível com Python 3.12.

Uso:
    python .github/scripts/check_allowed_paths.py --tracked   # git ls-files (CI)
    python .github/scripts/check_allowed_paths.py --staged    # área de stage (pre-commit)
    git ls-files -z | python .github/scripts/check_allowed_paths.py --stdin0
"""

from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
from collections.abc import Iterable, Sequence

# Itens permitidos na raiz: pastas (qualquer conteúdo, salvo os nomes proibidos) e arquivos.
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

# Nomes proibidos em qualquer profundidade (comparação sem diferenciar maiúsculas,
# porque Windows e macOS tratam "claude.md" e "CLAUDE.md" como o mesmo arquivo).
FORBIDDEN_NAMES: frozenset[str] = frozenset(
    name.casefold()
    for name in ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".mcp.json", ".claude.json", ".env")
)
FORBIDDEN_SEGMENTS: frozenset[str] = frozenset({".claude"})
FORBIDDEN_NAME_PATTERNS: tuple[str, ...] = ("*.tfstate", "*.tfstate.*", "prompt-*.md")
FORBIDDEN_FULL_PATHS: frozenset[str] = frozenset({"docs/status.md"})
ENV_EXAMPLE = ".env.example"


def normalize(path: str) -> str:
    """Usa "/" como separador e remove "./" inicial."""
    normalized = path.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _forbidden_reason(segments: Sequence[str], normalized: str) -> str | None:
    """Motivo da proibição por nome, em qualquer profundidade, ou None."""
    if normalized.casefold() in FORBIDDEN_FULL_PATHS:
        return f"caminho proibido ({normalized})"
    for segment in segments[:-1]:
        if segment.casefold() in FORBIDDEN_SEGMENTS:
            return f"pasta proibida ({segment}/)"
    name = segments[-1]
    folded = name.casefold()
    if folded == ENV_EXAMPLE:
        return None
    if folded in FORBIDDEN_NAMES:
        return f"nome proibido ({name})"
    if folded in FORBIDDEN_SEGMENTS:
        return f"nome proibido ({name})"
    if folded.startswith(".env."):
        return f"arquivo de ambiente proibido ({name}); só {ENV_EXAMPLE} é permitido"
    for pattern in FORBIDDEN_NAME_PATTERNS:
        if fnmatch.fnmatchcase(folded, pattern):
            return f"nome proibido (padrão {pattern})"
    return None


def check_path(path: str) -> str | None:
    """Devolve o motivo da proibição ou None se o caminho é permitido."""
    normalized = normalize(path)
    segments = [part for part in normalized.split("/") if part]
    if not segments or normalized.startswith("/") or ".." in segments:
        return "caminho vazio, absoluto ou com '..'"
    reason = _forbidden_reason(segments, normalized)
    if reason is not None:
        return reason
    top = segments[0]
    if len(segments) == 1:
        if top in ALLOWED_ROOT_FILES:
            return None
        return "fora da lista de permitidos na raiz"
    if top in ALLOWED_ROOT_DIRS:
        return None
    return "fora da lista de permitidos na raiz"


def find_violations(paths: Iterable[str]) -> list[tuple[str, str]]:
    """Lista (caminho, motivo) de cada caminho proibido, na ordem recebida."""
    violations: list[tuple[str, str]] = []
    for path in paths:
        reason = check_path(path)
        if reason is not None:
            violations.append((path, reason))
    return violations


def _git_paths(args: Sequence[str]) -> list[str]:
    result = subprocess.run(  # noqa: S603 - argumentos fixos, sem entrada externa
        ["git", *args, "-z"],  # noqa: S607 - git vem do PATH do ambiente de desenvolvimento
        check=True,
        capture_output=True,
    )
    return [item for item in result.stdout.decode("utf-8").split("\0") if item]


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--tracked", action="store_true", help="arquivos rastreados (git ls-files)")
    group.add_argument("--staged", action="store_true", help="arquivos no stage (pre-commit)")
    group.add_argument(
        "--stdin0", action="store_true", help="caminhos separados por NUL lidos da entrada padrão"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.tracked:
        paths = _git_paths(["ls-files"])
    elif args.staged:
        paths = _git_paths(["diff", "--cached", "--name-only", "--diff-filter=ACMR"])
    else:
        paths = [item for item in sys.stdin.buffer.read().decode("utf-8").split("\0") if item]

    violations = find_violations(paths)
    if violations:
        sys.stderr.write("Caminhos proibidos encontrados:\n")
        for path, reason in violations:
            sys.stderr.write(f"  {path}: {reason}\n")
        sys.stderr.write(f"{len(violations)} de {len(paths)} caminho(s) violam a regra.\n")
        return 1
    sys.stdout.write(f"OK: {len(paths)} caminho(s) verificado(s).\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
