"""Runtime settings read from environment variables and validated at startup."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR"})


class Environment(StrEnum):
    LOCAL = "local"
    CI = "ci"
    PROD = "prod"


class ConfigError(ValueError):
    """Raised when one or more settings are missing or invalid."""


@dataclass(frozen=True)
class Settings:
    environment: Environment
    log_level: str


def load_settings(environ: Mapping[str, str]) -> Settings:
    """Validate every setting and report all problems at once.

    Error messages name the variable and the accepted values but never echo the
    received value, because a misplaced secret could end up in a log.
    """
    problems: list[str] = []

    raw_environment = environ.get("PIPETEC_ENV")
    if raw_environment is not None:
        raw_environment = raw_environment.lower()
    environment: Environment | None = None
    if raw_environment is None:
        problems.append("PIPETEC_ENV is required")
    elif raw_environment not in {member.value for member in Environment}:
        allowed = ", ".join(member.value for member in Environment)
        problems.append(f"PIPETEC_ENV must be one of: {allowed}")
    else:
        environment = Environment(raw_environment)

    log_level = environ.get("PIPETEC_LOG_LEVEL", "INFO").upper()
    if log_level not in _LOG_LEVELS:
        problems.append(f"PIPETEC_LOG_LEVEL must be one of: {', '.join(sorted(_LOG_LEVELS))}")

    if problems or environment is None:
        raise ConfigError("; ".join(problems))
    return Settings(environment=environment, log_level=log_level)
