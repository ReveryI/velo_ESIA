"""Objets métier de l'outil (aucun accès réseau ni disque dans ce module)."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Station:
    """Une station (fichier station_information)."""

    station_id: str
    name: str
    lat: float
    lon: float
    capacity: int | None = None


@dataclass(frozen=True)
class StationStatus:
    """État d'une station à un instant donné (une ligne du CSV)."""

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
    """Relevé : l'état de toutes les stations à un instant."""

    timestamp: datetime
    statuses: list[StationStatus]