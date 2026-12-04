from pathlib import Path

import requests
import yaml

from velo_esia.config import DEFAULTS, config_path, write_default_config
from velo_esia.errors import ConfigError

REQUIRED_FEEDS = {"system_information", "station_information", "vehicle_types"}


def run(args):
    path = config_path()
    created = args.force or not path.exists()

    if created:
        write_default_config(path)

    try:
        with path.open(encoding="utf-8") as file:
            settings = yaml.safe_load(file) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"Impossible de lire la configuration {path} : {exc}") from exc

    if not isinstance(settings, dict):
        raise ConfigError(f"Configuration invalide : {path}")

    data_settings = settings.get("data", {})
    network_settings = settings.get("network", {})
    if not isinstance(data_settings, dict) or not isinstance(network_settings, dict):
        raise ConfigError(f"Configuration invalide : {path}")

    data_folder = Path(data_settings.get("folder", DEFAULTS["data"]["folder"]))
    gbfs_url = network_settings.get("gbfs_url", DEFAULTS["network"]["gbfs_url"])
    data_folder.mkdir(parents=True, exist_ok=True)

    print(f"Configuration {'créée' if created else 'conservée'} : {path}")
    print(f"Dossier de données créé : {data_folder}")

    try:
        catalog_response = requests.get(gbfs_url, timeout=10)
        catalog_response.raise_for_status()
        catalog = catalog_response.json()

        feeds = {}
        for language in catalog["data"].values():
            for feed in language.get("feeds", []):
                feeds[feed["name"]] = feed["url"]

        downloaded = {}
        for name in REQUIRED_FEEDS:
            response = requests.get(feeds[name], timeout=10)
            response.raise_for_status()
            downloaded[name] = response.json()

        station_count = len(downloaded["station_information"]["data"]["stations"])
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        print(f"Avertissement : connexion à V'Lille impossible ({exc})")
        return

    print(f"Connexion à V'Lille : OK ({station_count} stations)")

    print(Path(__file__).parent.parent.parent / "config" /"config.yaml")