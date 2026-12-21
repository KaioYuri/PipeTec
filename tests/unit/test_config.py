import pytest

from pipetec.config import ConfigError, Environment, load_settings

pytestmark = pytest.mark.unit


def test_valid_settings_are_loaded() -> None:
    settings = load_settings({"PIPETEC_ENV": "CI", "PIPETEC_LOG_LEVEL": "debug"})

    assert settings.environment is Environment.CI
    assert settings.log_level == "DEBUG"


def test_log_level_defaults_to_info() -> None:
    assert load_settings({"PIPETEC_ENV": "local"}).log_level == "INFO"


def test_missing_environment_is_rejected() -> None:
    with pytest.raises(ConfigError, match="PIPETEC_ENV is required"):
        load_settings({})


def test_all_problems_are_reported_together() -> None:
    with pytest.raises(ConfigError) as error:
        load_settings({"PIPETEC_ENV": "staging", "PIPETEC_LOG_LEVEL": "LOUD"})

    message = str(error.value)
    assert "PIPETEC_ENV must be one of" in message
    assert "PIPETEC_LOG_LEVEL must be one of" in message


def test_invalid_value_is_not_echoed() -> None:
    leaked = "ghp_notarealtoken123"

    with pytest.raises(ConfigError) as error:
        load_settings({"PIPETEC_ENV": leaked})

    assert leaked not in str(error.value)
