""" Chargement, priorité (CLI > config.yaml > défaut) et validation config.yaml """
import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from platformdirs import user_config_dir, user_data_dir

from velo_esia.errors import ConfigError

APP_NAME = "velo"
MIN_INTERVAL = 60 # secondes, imposé par le cahier des charges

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
    """Configuration validée de l'outil."""
    network_name: str
    gbfs_url: str
    data_folder: Path
    max_age_days: int
    collect_interval: int
    low_bikes: int
    low_docks: int
    dashboard_refresh: int
    log_level: str

def config_path() -> Path:
    """Renvoie le chemin de config.yaml.
    La variable d'environnement VELO_CONFIG permet de le remplacer
    (pratique pour les tests).
 """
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