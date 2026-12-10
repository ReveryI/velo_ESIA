"""Objets métier de l'outil (aucun accès réseau ni disque à l'import)."""

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import requests

from velo_esia.config import load_config


class RequestError(Exception):
    """Erreur lors du téléchargement des flux utilisés par les modèles."""


def get_config_URL() -> str:
    return load_config().gbfs_url


def _feed_url(feed_name: str) -> str:
    response = requests.get(get_config_URL(), timeout=10)
    try:
        response.raise_for_status()
        catalog = response.json()
        for language in catalog["data"].values():
            for feed in language["feeds"]:
                if feed["name"] == feed_name:
                    return feed["url"]
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise RequestError(f"Flux GBFS invalide : {feed_name}") from exc
    raise RequestError(f"Flux GBFS absent : {feed_name}")


def get_stations_url() -> str:
    return _feed_url("station_information")


def get_station_status() -> str:
    return _feed_url("station_status")


def get_stations() -> list[dict[str, Any]]:
    response = requests.get(get_stations_url(), timeout=10)
    try:
        response.raise_for_status()
        stations = response.json()["data"]["stations"]
        if not isinstance(stations, list):
            raise TypeError("liste des stations absente")
        return stations
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise RequestError("station_information invalide") from exc


DEFAULT_STATION: dict[str, Any] = {
    "station_id": "0",
    "name": "",
    "num_bikes_available": 0,
    "vehicle_types_available": [{"count": 0, "vehicle_type_id": ""}],
    "num_docks_available": 0,
    "is_installed": False,
    "is_renting": True,
    "is_returning": False,
    "last_reported": 0,
}

# Kept as a lazily populated compatibility value; importing this module does
# not make a network request.
STATIONS: list[dict[str, Any]] = []


class Station:
    """Informations statiques et état courant d'une station GBFS."""

    def __init__(
        self,
        station: dict[str, Any] | None = None,
        *,
        name: str | None = None,
        timestamp: datetime | None = None,
        last_reported: datetime | None = None,
        stations: list[dict[str, Any]] | None = None,
    ) -> None:
        record = station or DEFAULT_STATION
        self.stations = STATIONS if stations is None else stations
        self.station_id = str(record.get("station_id", ""))
        self.num_bikes_available = record.get("num_bikes_available", 0)
        self.vehicle_types_available = record.get("vehicle_types_available", [])
        self.num_docks_available = record.get("num_docks_available", 0)
        self.is_installed = bool(record.get("is_installed", False))
        self.is_renting = bool(record.get("is_renting", False))
        self.is_returning = bool(record.get("is_returning", False))
        self.last_reported = last_reported or self._reported_at(record.get("last_reported"))
        self.last_updated = timestamp
        self.name = name if name is not None else str(record.get("name", "")) or self.get_station_name()
        self.lat = record.get("lat")
        self.lon = record.get("lon")
        self.capacity = record.get("capacity")

    @staticmethod
    def _reported_at(value: Any) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        return datetime.fromtimestamp(value).astimezone()

    @property
    def bikes(self) -> int:
        return self.num_bikes_available

    @property
    def docks(self) -> int:
        return self.num_docks_available

    @property
    def timestamp(self) -> datetime | None:
        return self.last_updated

    @classmethod
    def from_dict(
        cls,
        station: dict[str, Any],
        *,
        name: str | None = None,
        timestamp: datetime | None = None,
        last_reported: datetime | None = None,
    ) -> "Station":
        return cls(
            station,
            name=name,
            timestamp=timestamp,
            last_reported=last_reported,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "station_id": self.station_id,
            "name": self.name,
            "num_bikes_available": self.num_bikes_available,
            "vehicle_types_available": self.vehicle_types_available,
            "num_docks_available": self.num_docks_available,
            "is_installed": self.is_installed,
            "is_renting": self.is_renting,
            "is_returning": self.is_returning,
            "last_reported": self.last_reported,
            "lat": self.lat,
            "lon": self.lon,
            "capacity": self.capacity,
        }

    def get_station_name(self) -> str:
        for station in self.stations:
            if str(station.get("station_id", "")) == self.station_id:
                return str(station.get("name", ""))
        return ""


def generate_stations() -> list[Station]:
    static_stations = get_stations()
    response = requests.get(get_station_status(), timeout=10)
    try:
        response.raise_for_status()
        records = response.json()["data"]["stations"]
        if not isinstance(records, list):
            raise TypeError("liste des états absente")
        return [Station(record, stations=static_stations) for record in records]
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise RequestError("station_status invalide") from exc


StationStatus = Station


@dataclass(frozen=True)
class Snapshot:
    """État de toutes les stations à l'heure indiquée par le flux."""

    last_updated: datetime
    stations: list[Station]

    @property
    def timestamp(self) -> datetime:
        return self.last_updated

    @property
    def statuses(self) -> list[Station]:
        return self.stations


class Config:
    """Compatibilité avec l'ancien objet de configuration."""

    def __init__(self, config: dict[str, Any]):
        self._network: dict[str, Any] = config.get("network", {})
        self._data: dict[str, Any] = config.get("data", {})
        self._refresh: dict[str, Any] = config.get("refresh", {})
        self._collect: dict[str, Any] = config.get("collect", {})
        self._alerts: dict[str, Any] = config.get("alerts", {})
        self._dashboard: dict[str, Any] = config.get("dashboard", {})
        self.logging = config.get("logging", {})
        self.level = self.logging.get("level", "INFO")
        self.file = config.get("file", "/velo_ESIA/velo.log")
        self.data = type("DataConfig", (), {"folder": self.folder})()
        self.network_config = type(
            "NetworkConfig", (), {"name": self.network_name, "gbfs_url": self.gbfs_url}
        )()

    @property
    def network_name(self) -> str:
        return self._network.get("name", "")

    @property
    def collect_interval(self) -> int:
        return self._collect.get("interval_seconds", 120)

    @property
    def folder(self) -> str:
        return self._data.get("folder", "/velo_ESIA/")

    @property
    def network(self) -> str:
        return self._network.get("name", "")

    @property
    def gbfs_url(self) -> str:
        return self._network.get("gbfs_url", "")

    @property
    def interval_seconds(self) -> int:
        return self.collect_interval

    @property
    def max_age_days(self) -> int:
        return self._refresh.get("max_age_days", 7)

    @property
    def low_bikes(self) -> int:
        return self._alerts.get("low_bikes", 2)

    @property
    def low_docks(self) -> int:
        return self._alerts.get("low_docks", 2)

    @property
    def refresh_seconds(self) -> int:
        return self._dashboard.get("refresh_seconds", 60)

    def set_something(self, param: str, *args: Any, **kwargs: Any) -> None:
        ...

    def edit(self, param: str, *args: Any, **kwargs: Any) -> None:
        ...
