"""Commande velo status."""

import argparse
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from velo_esia import gbfs
from velo_esia.config import load_config
from velo_esia.errors import DataError
from velo_esia.logging_utils import setup_logging
from velo_esia.storage import network_dir

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StationStatus:
    """État d'une station à un instant donné."""

    timestamp: datetime
    station_id: str
    bikes: int
    docks: int
    is_installed: bool
    is_renting: bool
    is_returning: bool
    last_reported: datetime


@dataclass(frozen=True)
class Snapshot:
    """Relevé de l'état de toutes les stations à un instant."""

    timestamp: datetime
    statuses: list[StationStatus]


def check_static_files(directory: Path, max_age_days: int) -> None:
    """Prévient si au moins un fichier statique est ancien ou absent."""
    for name in gbfs.STATIC_FEEDS:
        path = directory / f"{name}.json"
        try:
            age = (time.time() - path.stat().st_mtime) / 86400
        except OSError:
            logger.warning(
                "Fichiers statiques absents ou illisibles : lancez velo refresh"
            )
            return
        if age > max_age_days:
            logger.warning("Fichiers statiques anciens : lancez velo refresh")
            return


def get_snapshot(gbfs_url: str) -> Snapshot:
    """Récupère le flux station_status et construit un relevé."""
    catalog = gbfs.get_json(gbfs_url)
    try:
        urls = {}
        for language in catalog["data"].values():
            for feed in language["feeds"]:
                urls[feed["name"]] = feed["url"]
        url = urls["station_status"]
    except (KeyError, TypeError, AttributeError) as exc:
        raise DataError("Le flux station_status est absent ou invalide") from exc

    data = gbfs.get_json(url)
    try:
        timestamp = datetime.fromtimestamp(data["last_updated"]).astimezone()
        statuses = []
        stations = data["data"]["stations"]
        if not isinstance(stations, list):
            raise TypeError("liste des stations absente")
        for station in stations:
            bikes = station["num_bikes_available"]
            docks = station["num_docks_available"]
            if (
                type(bikes) is not int
                or type(docks) is not int
                or min(bikes, docks) < 0
            ):
                raise TypeError("nombre de vélos ou de places invalide")
            flags = [
                station[key] for key in ("is_installed", "is_renting", "is_returning")
            ]
            if any(
                type(flag) not in (int, bool) or flag not in (0, 1) for flag in flags
            ):
                raise ValueError("état de station invalide")
            statuses.append(
                StationStatus(
                    timestamp=timestamp,
                    station_id=str(station["station_id"]),
                    bikes=bikes,
                    docks=docks,
                    is_installed=bool(flags[0]),
                    is_renting=bool(flags[1]),
                    is_returning=bool(flags[2]),
                    last_reported=datetime.fromtimestamp(
                        station["last_reported"]
                    ).astimezone(),
                )
            )
        return Snapshot(timestamp, statuses)
    except (KeyError, TypeError, ValueError, OSError, OverflowError) as exc:
        raise DataError(f"station_status invalide : {exc}") from exc


def in_service(status: StationStatus) -> bool:
    """Une station est en service si les trois indicateurs sont vrais."""
    return status.is_installed and status.is_renting and status.is_returning


def compute_status(snapshot: Snapshot) -> dict[str, int | float]:
    """Calcule les statistiques du réseau, sans gérer l'affichage."""
    active = [station for station in snapshot.statuses if in_service(station)]
    bikes = sum(station.bikes for station in active)
    docks = sum(station.docks for station in active)
    return {
        "total": len(snapshot.statuses),
        "active": len(active),
        "inactive": len(snapshot.statuses) - len(active),
        "empty": sum(station.bikes == 0 for station in active),
        "full": sum(station.docks == 0 for station in active),
        "bikes": bikes,
        "docks": docks,
        "fill_rate": 100 * bikes / (bikes + docks) if bikes + docks else 0,
    }


def display_status(network: str, snapshot: Snapshot) -> None:
    """Affiche les statistiques calculées pour le relevé."""
    stats = compute_status(snapshot)
    print(f"{network} - données du {snapshot.timestamp:%d/%m/%Y à %H:%M}")
    print(
        f"Stations    en service {stats['active']} / {stats['total']}"
        f"    hors service {stats['inactive']}"
    )
    print(f"            vides {stats['empty']}    pleines {stats['full']}")
    print(f"Vélos       disponibles {stats['bikes']}    places libres {stats['docks']}")
    print(f"            taux de remplissage {stats['fill_rate']:.0f} %")


def run(args: argparse.Namespace) -> None:
    """Télécharge un relevé récent et affiche l'état du réseau."""
    config = load_config()
    setup_logging(config.log_level, config.folder / "velo.log")
    directory = network_dir(config.folder, config.network_name)
    check_static_files(directory, config.max_age_days)
    snapshot = get_snapshot(config.gbfs_url)
    display_status(config.network_name, snapshot)
