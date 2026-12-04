"""Tests de la lecture et de la validation de la configuration."""

from pathlib import Path

import pytest

from velo_esia.config import load_config, pick, write_default_config
from velo_esia.errors import ConfigError
def test_default_config_is_valid(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    write_default_config(path)
    config = load_config(path)
    assert config.network_name == "V'Lille"
    assert config.collect_interval == 120
    assert config.low_bikes == 2
def test_missing_values_use_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("alerts:\n low_bikes: 5\n", encoding="utf-8")
    config = load_config(path)
    assert config.low_bikes == 5 # valeur du fichier
    assert config.low_docks == 2 # valeur par défaut du code


def test_interval_below_minimum_names_the_setting(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("collect:\n interval_seconds: 10\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="collect.interval_seconds"):
        load_config(path)

@pytest.mark.parametrize("bad", ["abc", "true", "-1", "2.5"])
def test_invalid_threshold(tmp_path: Path, bad: str) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(f"alerts:\n low_bikes: {bad}\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="alerts.low_bikes"):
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
    assert pick(5, 2) == 5 # l'option l'emporte
    assert pick(None, 2) == 2 # sinon la configuration
    assert pick(0, 2) == 0 # 0 est une vraie valeur, pas une absence
