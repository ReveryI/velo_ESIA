"""Calculs métier sur les stations et sur l'historique."""

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime

from velo_esia.errors import DataError


def _value(station: object, name: str, default: object = None) -> object:
    """Retourne un champ depuis un objet ou un dictionnaire."""
    if isinstance(station, Mapping):
        return station.get(name, default)
    return getattr(station, name, default)


def station_id(station: object) -> str:
    """Retourne l'identifiant normalisé d'une station."""
    value = _value(station, "station_id", _value(station, "id", ""))
    return str(value)


def bikes_available(station: object) -> int:
    """Retourne le nombre de vélos disponibles."""
    value = _value(station, "bikes", _value(station, "num_bikes_available", 0))
    return int(value)


def docks_available(station: object) -> int:
    """Retourne le nombre de places libres."""
    value = _value(station, "docks", _value(station, "num_docks_available", 0))
    return int(value)


def _fold(value: str) -> str:
    """Met le texte en minuscules et sans accent pour les recherches."""
    normalized = unicodedata.normalize("NFKD", value)
    return "".join(char for char in normalized if not unicodedata.combining(char)).casefold()


def in_service(station: object) -> bool:
    """Indique si la station est installée, loue des vélos et accepte les retours."""
    return bool(
        _value(station, "is_installed", False)
        and _value(station, "is_renting", False)
        and _value(station, "is_returning", False)
    )


def station_state(station: object, low_bikes: int = 2, low_docks: int = 2) -> str:
    """Classe une station hors service, vide ou pleine selon ses compteurs."""
    if not in_service(station):
        return "hors service"
    bikes = bikes_available(station)
    docks = docks_available(station)
    if bikes <= low_bikes:
        return "vide"
    if docks <= low_docks:
        return "pleine"
    return "normal"


def summarize(stations: Iterable[object]) -> dict[str, int | float]:
    """Calcule les statistiques globales du réseau."""
    rows = list(stations)
    active = [station for station in rows if in_service(station)]
    bike_count = sum(bikes_available(station) for station in active)
    dock_count = sum(docks_available(station) for station in active)
    return {
        "total": len(rows),
        "active": len(active),
        "inactive": len(rows) - len(active),
        "empty": sum(bikes_available(station) == 0 for station in active),
        "full": sum(docks_available(station) == 0 for station in active),
        "bikes": bike_count,
        "docks": dock_count,
        "fill_rate": 100 * bike_count / (bike_count + dock_count)
        if bike_count + dock_count
        else 0,
    }


def unknown_stations(
    station_ids: Iterable[str], names: Mapping[str, str]
) -> list[str]:
    """Liste les identifiants absents de la liste locale, sans doublon."""
    unknown: list[str] = []
    for station_id_value in station_ids:
        station_id_value = str(station_id_value)
        if station_id_value not in names and station_id_value not in unknown:
            unknown.append(station_id_value)
    return unknown


def search_stations(
    stations: Iterable[object], text: str
) -> list[tuple[str, str]]:
    """Recherche les stations par nom avec une expression régulière."""
    try:
        pattern = re.compile(_fold(text), re.IGNORECASE)
    except re.error as exc:
        raise DataError(f"Expression régulière invalide : {text}") from exc

    results: list[tuple[str, str]] = []
    for station in stations:
        station_name = str(
            _value(station, "name", _value(station, "station_name", ""))
        )
        station_id_value = station_id(station)
        if pattern.search(_fold(station_name)):
            results.append((station_id_value, station_name))
    return results


def compute_alerts(
    stations: Iterable[object], low_bikes: int = 2, low_docks: int = 2
) -> dict[str, list[object]]:
    """Sépare les stations hors service, presque vides et presque pleines."""
    alerts: dict[str, list[object]] = {
        "inactive": [],
        "empty": [],
        "full": [],
    }
    for station in stations:
        if not in_service(station):
            alerts["inactive"].append(station)
        elif bikes_available(station) <= low_bikes:
            alerts["empty"].append(station)
        elif docks_available(station) <= low_docks:
            alerts["full"].append(station)
    return alerts


def favorite_rows(
    favorites: Iterable[str],
    stations: Iterable[object],
    names: Mapping[str, str],
    low_bikes: int = 2,
    low_docks: int = 2,
    previous: Iterable[object] | None = None,
) -> list[dict[str, object]]:
    """Construit les lignes d'affichage des favoris, avec leurs évolutions."""
    current = {station_id(station): station for station in stations}
    old = (
        {station_id(station): station for station in previous}
        if previous is not None
        else {}
    )
    rows: list[dict[str, object]] = []
    for station_id_value in favorites:
        station = current.get(str(station_id_value))
        if station is None:
            continue
        bikes = bikes_available(station)
        docks = docks_available(station)
        previous_station = old.get(str(station_id_value))
        delta_bikes = (
            bikes - bikes_available(previous_station)
            if previous_station is not None
            else None
        )
        delta_docks = (
            docks - docks_available(previous_station)
            if previous_station is not None
            else None
        )
        rows.append(
            {
                "station_id": str(station_id_value),
                "name": names.get(str(station_id_value), str(_value(station, "name", ""))),
                "bikes": bikes,
                "docks": docks,
                "state": station_state(station, low_bikes, low_docks),
                "delta_bikes": delta_bikes,
                "delta_docks": delta_docks,
            }
        )
    return rows


def get_periods(
    snapshots: Sequence[object], interval: int
) -> list[list[object]]:
    """Sépare l'historique dès qu'un écart atteint trois intervalles."""
    ordered = sorted(snapshots, key=lambda snapshot: _snapshot_timestamp(snapshot))
    periods: list[list[object]] = []
    for snapshot in ordered:
        if not periods:
            periods.append([snapshot])
            continue
        previous = periods[-1][-1]
        gap = (
            _snapshot_timestamp(snapshot) - _snapshot_timestamp(previous)
        ).total_seconds()
        if gap >= 3 * interval:
            periods.append([snapshot])
        else:
            periods[-1].append(snapshot)
    return periods


def _snapshot_timestamp(snapshot: object) -> datetime:
    value = _value(snapshot, "timestamp", _value(snapshot, "last_updated"))
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value)
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    raise DataError("Relevé sans horodatage valide")


def calculate_metrics(rows: Iterable[object]) -> dict[str, float]:
    """Calcule les moyennes et les proportions pour les lignes disponibles."""
    values = list(rows)
    count = len(values)
    if count == 0:
        return {
            "avg_bikes": 0,
            "avg_docks": 0,
            "empty_rate": 0,
            "full_rate": 0,
        }
    return {
        "avg_bikes": sum(bikes_available(row) for row in values) / count,
        "avg_docks": sum(docks_available(row) for row in values) / count,
        "empty_rate": 100 * sum(bikes_available(row) == 0 for row in values) / count,
        "full_rate": 100 * sum(docks_available(row) == 0 for row in values) / count,
    }


def group_data(
    rows: Iterable[object], by: str | None
) -> dict[object, list[object]]:
    """Regroupe les lignes par station, heure, jour de semaine ou date."""
    groups: dict[object, list[object]] = {}
    for row in rows:
        timestamp = _value(row, "timestamp")
        if not isinstance(timestamp, datetime):
            timestamp = _snapshot_timestamp(row)
        if by == "station":
            key: object = station_id(row)
        elif by == "hour":
            key = timestamp.hour
        elif by == "weekday":
            key = timestamp.weekday()
        elif by == "day":
            key = timestamp.date()
        else:
            key = "Total"
        groups.setdefault(key, []).append(row)
    return groups
