"""Chemins et écriture des fichiers de données."""

import csv
import json
import re
from datetime import datetime
from pathlib import Path

from velo_esia.errors import DataError
from velo_esia.models import Snapshot, Station


def network_dir(data_folder: Path, network_name: str) -> Path:
    """Dossier du réseau : « V'Lille » -> <data_folder>/vlille."""
    slug = re.sub(r"[^a-z0-9]+", "", network_name.lower()) or "reseau"
    return data_folder / slug


def save_static_feeds(directory: Path, feeds: dict[str, dict]) -> None:
    """Écrit les trois JSON (écriture atomique) et crée le dossier history/."""
    try:
        (directory / "history").mkdir(parents=True, exist_ok=True)
        for name, content in feeds.items():
            target = directory / f"{name}.json"
            temporary = target.with_suffix(".json.tmp")
            with temporary.open("w", encoding="utf-8") as file:
                json.dump(content, file, ensure_ascii=False)
            temporary.replace(target)  # un Ctrl+C ne laisse jamais un fichier corrompu
    except OSError as exc:
        raise DataError(f"Impossible d'écrire dans {directory} : {exc}") from exc


def load_station_names(directory: Path) -> dict[str, str]:
    """Lit les identifiants et noms depuis station_information.json."""
    try:
        with (directory / "station_information.json").open(encoding="utf-8") as file:
            records = json.load(file)["data"]["stations"]
        if not isinstance(records, list):
            raise TypeError("liste des stations absente")
        stations = [Station.from_dict(record) for record in records]
        if any(not station.station_id or not station.name for station in stations):
            raise TypeError("identifiant ou nom de station invalide")
        return {station.station_id: station.name for station in stations}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DataError(
            "station_information invalide ou absent : lancez velo refresh"
        ) from exc


def load_favorites(directory: Path) -> list[str]:
    """Lit les identifiants favoris ; une liste absente équivaut à aucun favori."""
    path = directory / "favorites.json"
    try:
        with path.open(encoding="utf-8") as file:
            favorites = json.load(file)
        if not isinstance(favorites, list) or any(
            not isinstance(station_id, str) or not station_id for station_id in favorites
        ):
            raise ValueError("liste de favoris invalide")
        return favorites
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise DataError(f"Impossible de lire les favoris dans {path} : {exc}") from exc


def save_favorites(directory: Path, favorites: list[str]) -> None:
    """Enregistre les favoris de manière atomique."""
    path = directory / "favorites.json"
    temporary = path.with_suffix(".json.tmp")
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(favorites, file, ensure_ascii=False, indent=2)
        temporary.replace(path)
    except OSError as exc:
        raise DataError(f"Impossible d'écrire les favoris dans {path} : {exc}") from exc


def history_dir(directory: Path) -> Path:
    """Crée et renvoie le dossier des relevés CSV."""
    history = directory / "history"
    try:
        history.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise DataError(f"Impossible de créer le dossier d'historique {history} : {exc}") from exc
    return history


def append_snapshot(history: Path, snapshot: Snapshot) -> Path:
    """Ajoute un relevé dans le CSV correspondant à son jour local."""
    path = history / f"{snapshot.last_updated:%Y-%m-%d}.csv"
    fields = (
        "timestamp",
        "station_id",
        "bikes",
        "docks",
        "is_installed",
        "is_renting",
        "is_returning",
        "last_reported",
    )
    try:
        history.mkdir(parents=True, exist_ok=True)
        write_header = not path.exists() or path.stat().st_size == 0
        with path.open("a", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            if write_header:
                writer.writeheader()
            for station in snapshot.stations:
                writer.writerow(
                    {
                        "timestamp": snapshot.last_updated.isoformat(),
                        "station_id": station.station_id,
                        "bikes": station.bikes,
                        "docks": station.docks,
                        "is_installed": station.is_installed,
                        "is_renting": station.is_renting,
                        "is_returning": station.is_returning,
                        "last_reported": station.last_reported.isoformat(),
                    }
                )
    except (OSError, csv.Error) as exc:
        raise DataError(f"Impossible d'enregistrer le relevé dans {path} : {exc}") from exc
    return path


def last_recorded_timestamp(history: Path) -> datetime | None:
    """Renvoie la dernière date valide, en ignorant les lignes CSV corrompues."""
    try:
        paths = sorted(history.glob("*.csv"), reverse=True)
        for path in paths:
            with path.open("rb") as file:
                file.seek(0, 2)
                position = file.tell()
                pending = b""
                while position:
                    size = min(position, 8192)
                    position -= size
                    file.seek(position)
                    parts = (file.read(size) + pending).split(b"\n")
                    pending = parts.pop(0)
                    for line in reversed(parts):
                        timestamp = _timestamp_from_csv_line(line)
                        if timestamp is not None:
                            return timestamp
                timestamp = _timestamp_from_csv_line(pending)
                if timestamp is not None:
                    return timestamp
    except OSError as exc:
        raise DataError(f"Impossible de lire le dernier relevé dans {history} : {exc}") from exc
    return None


def _timestamp_from_csv_line(line: bytes) -> datetime | None:
    """Lit l'horodatage de la première colonne d'une ligne CSV."""
    try:
        row = next(csv.reader([line.decode("utf-8", errors="replace")], strict=True))
        if not row or row[0] == "timestamp":
            return None
        timestamp = datetime.fromisoformat(row[0])
    except (csv.Error, StopIteration, ValueError):
        return None
    return timestamp if timestamp.tzinfo is not None else None