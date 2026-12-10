"""Seul module qui utilise requests : téléchargement des flux GBFS."""

from collections.abc import Mapping
from datetime import datetime

import requests

from velo_esia.errors import DataError, NetworkError
from velo_esia.models import Snapshot, Station

STATIC_FEEDS = ("system_information", "station_information", "vehicle_types")


def get_json(url: str) -> dict:
    """Télécharge un JSON ou lève NetworkError / DataError."""
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        content = response.json()
    except requests.RequestException as exc:
        raise NetworkError(f"Réseau indisponible ({url}) : {exc}") from exc
    except ValueError as exc:
        raise DataError(f"Réponse invalide (pas du JSON) : {url}") from exc
    if not isinstance(content, dict) or "data" not in content:
        raise DataError(f"Réponse invalide (champ « data » absent) : {url}")
    return content


def download_static_feeds(gbfs_url: str) -> dict[str, dict]:
    """Découvre les flux à partir de gbfs.json et télécharge les trois fichiers rares."""
    catalog = get_json(gbfs_url)
    try:
        urls = {
            feed["name"]: feed["url"]
            for language in catalog["data"].values()
            for feed in language["feeds"]
        }
    except (KeyError, TypeError, AttributeError) as exc:
        raise DataError(f"gbfs.json invalide : {gbfs_url}") from exc

    feeds = {}
    for name in STATIC_FEEDS:  # tuple : ordre stable
        if name not in urls:
            raise DataError(f"Le réseau ne fournit pas le flux « {name} »")
        feeds[name] = get_json(urls[name])
    return feeds


def count_stations(feeds: dict[str, dict]) -> int:
    """Nombre de stations de station_information."""
    try:
        return len(feeds["station_information"]["data"]["stations"])
    except (KeyError, TypeError) as exc:
        raise DataError("station_information invalide : liste des stations absente") from exc


def fetch_snapshot(gbfs_url: str, names: Mapping[str, str] | None = None) -> Snapshot:
    """Télécharge le flux station_status et construit un relevé exploitable."""
    catalog = get_json(gbfs_url)
    try:
        urls = {
            feed["name"]: feed["url"]
            for language in catalog["data"].values()
            for feed in language["feeds"]
        }
        status_url = urls["station_status"]
    except (KeyError, TypeError, AttributeError) as exc:
        raise DataError("Le flux station_status est absent ou invalide") from exc

    content = get_json(status_url)
    try:
        last_updated = datetime.fromtimestamp(content["last_updated"]).astimezone()
        raw_stations = content["data"]["stations"]
        if not isinstance(raw_stations, list):
            raise TypeError("liste des stations absente")

        stations = []
        for raw in raw_stations:
            bikes = raw["num_bikes_available"]
            docks = raw["num_docks_available"]
            flags = [raw[key] for key in ("is_installed", "is_renting", "is_returning")]
            reported = datetime.fromtimestamp(raw["last_reported"]).astimezone()
            if (
                type(bikes) is not int
                or type(docks) is not int
                or min(bikes, docks) < 0
                or any(type(flag) not in (int, bool) or flag not in (0, 1) for flag in flags)
                or not str(raw["station_id"])
            ):
                raise ValueError("état de station invalide")
            station_name = names.get(str(raw["station_id"]), "") if names else ""
            stations.append(
                Station.from_dict(
                    raw,
                    name=station_name,
                    timestamp=last_updated,
                    last_reported=reported,
                )
            )
        return Snapshot(last_updated, stations)
    except (KeyError, TypeError, ValueError, OSError, OverflowError) as exc:
        raise DataError(f"station_status invalide : {exc}") from exc