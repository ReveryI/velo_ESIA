"""Seul module qui utilise requests : téléchargement des flux GBFS."""

import requests

from velo_esia.errors import DataError, NetworkError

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