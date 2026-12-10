"""Tests de la lecture et de la validation de la configuration."""

from pathlib import Path

import pytest

from velo_esia.config import (
    config_path,
    default_config_dict,
    load_config,
    pick,
    write_default_config,
)
from velo_esia.errors import ConfigError


def test_default_config_is_valid(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    write_default_config(path)
    config = load_config(path)
    assert config.network_name == "V'Lille"
    assert config.collect_interval == 120
    assert config.low_bikes == 2
    assert config.low_docks == 2
    assert config.refresh_seconds == 60
    assert config.max_age_days == 7
    assert config.log_level == "INFO"


def test_default_config_dict_returns_independent_copy() -> None:
    first = default_config_dict()
    second = default_config_dict()
    first["alerts"]["low_bikes"] = 99
    assert second["alerts"]["low_bikes"] == 2


def test_config_path_uses_env_var(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    custom = tmp_path / "custom.yaml"
    monkeypatch.setenv("VELO_CONFIG", str(custom))
    assert config_path() == custom


def test_config_path_default_without_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VELO_CONFIG", raising=False)
    assert config_path().name == "config.yaml"


def test_missing_values_use_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("alerts:\n  low_bikes: 5\n", encoding="utf-8")
    config = load_config(path)
    assert config.low_bikes == 5  # valeur du fichier
    assert config.low_docks == 2  # valeur par défaut du code


def test_empty_yaml_uses_all_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("", encoding="utf-8")
    config = load_config(path)
    assert config.network_name == "V'Lille"
    assert config.collect_interval == 120


def test_load_config_reads_from_velo_config_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("alerts:\n  low_docks: 4\n", encoding="utf-8")
    monkeypatch.setenv("VELO_CONFIG", str(path))
    config = load_config()
    assert config.low_docks == 4


def test_interval_below_minimum_names_the_setting(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("collect:\n  interval_seconds: 10\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"collect\.interval_seconds"):
        load_config(path)


def test_dashboard_refresh_below_minimum_names_the_setting(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("dashboard:\n  refresh_seconds: 30\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"dashboard\.refresh_seconds"):
        load_config(path)


def test_max_age_days_below_minimum_names_the_setting(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("refresh:\n  max_age_days: 0\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"refresh\.max_age_days"):
        load_config(path)


@pytest.mark.parametrize("bad", ["abc", "true", "-1", "2.5"])
def test_invalid_threshold(tmp_path: Path, bad: str) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(f"alerts:\n  low_bikes: {bad}\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"alerts\.low_bikes"):
        load_config(path)


def test_invalid_low_docks(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("alerts:\n  low_docks: -2\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"alerts\.low_docks"):
        load_config(path)


@pytest.mark.parametrize(
    ("yaml_text", "expected_setting"),
    [
        ("network:\n  name: ''\n", r"network\.name"),
        ("network:\n  gbfs_url: '   '\n", r"network\.gbfs_url"),
        ("data:\n  folder: ''\n", r"data\.folder"),
    ],
)
def test_empty_string_settings_rejected(
    tmp_path: Path, yaml_text: str, expected_setting: str
) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(yaml_text, encoding="utf-8")
    with pytest.raises(ConfigError, match=expected_setting):
        load_config(path)


def test_log_level_case_insensitive_and_validated(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("logging:\n  level: debug\n", encoding="utf-8")
    assert load_config(path).log_level == "DEBUG"

    path.write_text("logging:\n  level: BAVARD\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"logging\.level"):
        load_config(path)


def test_non_dict_section_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("alerts: 42\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="alerts"):
        load_config(path)


def test_non_dict_yaml_root_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("- element1\n- element2\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="racine YAML"):
        load_config(path)


def test_invalid_yaml(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("network: [pas fermé\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="YAML"):
        load_config(path)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="velo init"):
        load_config(tmp_path / "absent.yaml")


def test_pick_priority() -> None:
    assert pick(5, 2) == 5  # l'option l'emporte
    assert pick(None, 2) == 2  # sinon la configuration
    assert pick(0, 2) == 0  # 0 est une vraie valeur, pas une absence
