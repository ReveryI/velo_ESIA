"""Chargement, priorité (CLI > config.yaml > défaut) et validation de config.yaml."""

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from platformdirs import user_config_dir, user_data_dir

from velo_esia.errors import ConfigError

APP_NAME = "velo"
MIN_INTERVAL = 60  # secondes, imposé par le cahier des charges
MIN_DASHBOARD_REFRESH = 60

DEFAULTS: dict[str, Any] = {
    "network": {
        "name": "V'Lille",
        "gbfs_url": "https://media.ilevia.fr/opendata/gbfs.json",
    },
    "data": {"folder": user_data_dir(APP_NAME, appauthor=False)},
    "refresh": {"max_age_days": 7},
    "collect": {"interval_seconds": 120},
    "alerts": {"low_bikes": 2, "low_docks": 2},
    "dashboard": {"refresh_seconds": 60},
    "logging": {"level": "INFO"},
}
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


@dataclass(frozen=True)
class Config:
    """Réglages validés, lus par toutes les commandes."""

    network_name: str
    gbfs_url: str
    folder: Path
    max_age_days: int
    collect_interval: int
    low_bikes: int
    low_docks: int
    refresh_seconds: int
    log_level: str


def config_path() -> Path:
    """Renvoie le chemin de config.yaml (variable VELO_CONFIG si définie)."""
    env = os.environ.get("VELO_CONFIG")
    if env:
        return Path(env)
    return Path(user_config_dir(APP_NAME, appauthor=False)) / "config.yaml"

def default_config_dict() -> dict[str, Any]:
    """Renvoie une copie indépendante des valeurs par défaut."""
    return copy.deepcopy(DEFAULTS)

def write_default_config(path: Path) -> None:
    """Écrit config.yaml avec les valeurs par défaut."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(default_config_dict(), f, allow_unicode=True, sort_keys=False)
def _merge(defaults: dict[str, Any], user: dict[str, Any]) -> dict[str, Any]:
    """Fusionne récursivement les valeurs de l'utilisateur dans les défauts."""
    result = copy.deepcopy(defaults)
    for key, value in user.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def pick(option: Any, configured: Any) -> Any:
    """Retourne l'option CLI si elle est explicitement renseignée."""
    return configured if option is None else option


def _integer_setting(settings: dict[str, Any], section: str, key: str, minimum: int) -> int:
    value = settings[section][key]
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ConfigError(f"{section}.{key}")
    return value


def _string_setting(settings: dict[str, Any], section: str, key: str) -> str:
    value = settings[section][key]
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{section}.{key}")
    return value


def load_config(path: Path | None = None) -> Config:
    """Lit, fusionne avec les défauts et valide une configuration."""
    path = Path(path) if path else config_path()
    if not path.exists():
        raise ConfigError(f"Configuration absente : executez 'velo init' pour la creer ({path})")

    try:
        with path.open("r", encoding="utf-8") as file:
            user = yaml.safe_load(file)
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML invalide dans {path} : {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"Impossible de lire la configuration {path} : {exc}") from exc

    if user is None:
        user = {}
    if not isinstance(user, dict):
        raise ConfigError(f"Configuration invalide : racine YAML attendue ({path})")

    settings = _merge(DEFAULTS, user)

    for section in settings:
        if not isinstance(settings[section], dict):
            raise ConfigError(f"{section}")
    for section in ("network", "data", "refresh", "collect", "alerts", "dashboard", "logging"):
        if not isinstance(settings.get(section), dict):
            raise ConfigError(f"{section}")

    _string_setting(settings, "network", "name")
    _string_setting(settings, "network", "gbfs_url")
    _string_setting(settings, "data", "folder")

    interval = _integer_setting(settings, "collect", "interval_seconds", MIN_INTERVAL)
    max_age_days = _integer_setting(settings, "refresh", "max_age_days", 1)
    low_bikes = _integer_setting(settings, "alerts", "low_bikes", 0)
    low_docks = _integer_setting(settings, "alerts", "low_docks", 0)
    refresh_seconds = _integer_setting(
        settings, "dashboard", "refresh_seconds", MIN_DASHBOARD_REFRESH
    )

    level = settings["logging"]["level"]
    if not isinstance(level, str) or level.upper() not in LOG_LEVELS:
        raise ConfigError("logging.level")

    return Config(
        network_name=settings["network"]["name"],
        gbfs_url=settings["network"]["gbfs_url"],
        folder=Path(settings["data"]["folder"]).expanduser(),
        max_age_days=max_age_days,
        collect_interval=interval,
        low_bikes=low_bikes,
        low_docks=low_docks,
        refresh_seconds=refresh_seconds,
        log_level=level.upper(),
    )