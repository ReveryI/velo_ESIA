"""Commande velo station."""

import argparse
import json
import re
from pathlib import Path

from velo_esia.config import load_config
from velo_esia.errors import DataError
from velo_esia.logging_utils import setup_logging
from velo_esia.storage import network_dir


def load_stations(directory: Path) -> list[dict]:
    """Lit les stations enregistrées par init ou refresh."""
    try:
        with (directory / "station_information.json").open(encoding="utf-8") as file:
            data = json.load(file)["data"]["stations"]
        if not isinstance(data, list):
            raise ValueError("liste des stations absente")
        stations = []
        for station in data:
            name = station["name"]
            if not isinstance(name, str):
                raise ValueError("nom de station invalide")
            stations.append(
                {
                    "station_id": str(station["station_id"]),
                    "name": name,
                    "lat": float(station["lat"]),
                    "lon": float(station["lon"]),
                    "capacity": station.get("capacity"),
                }
            )
        return stations
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DataError(
            "station_information invalide ou absent : lancez velo refresh"
        ) from exc


def station_list(stations: list[dict]) -> None:
    """Affiche les identifiants et les noms des stations."""
    print(f"{'ID':<8} Station")
    for station in stations:
        print(f"{station['station_id']:<8} {station['name']}")


def station_search(stations: list[dict], search: str) -> None:
    """Recherche partielle par expression régulière, sans tenir compte de la casse."""
    try:
        pattern = re.compile(search, re.IGNORECASE)
    except re.error as exc:
        raise DataError(f"Expression régulière invalide : {exc}") from exc

    results = []
    for station in stations:
        if pattern.search(station["name"]):
            results.append(station)
    if results:
        station_list(results)
    else:
        print("Aucune station trouvée.")


def run(args: argparse.Namespace) -> None:
    """Lance la recherche ou affiche toutes les stations."""
    config = load_config()
    directory = network_dir(config.folder, config.network_name)
    setup_logging(config.log_level, config.folder / "velo.log")
    stations = load_stations(directory)
    if args.action == "search":
        station_search(stations, args.texte)
    else:
        station_list(stations)
