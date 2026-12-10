"""Objets métier de l'outil (aucun accès réseau ni disque dans ce module)."""

import requests
from typing import Any
from copy import deepcopy
from config import load_config

class RequestError(Exception):
    pass

def get_config_URL():
    return load_config().gbfs_url

def get_stations_url():
    r = requests.get(get_config_URL())
    return r.json()["data"]["en"]["feeds"][0]["url"]

def get_station_status():
    r = requests.get(get_config_URL())
    return r.json()["data"]["en"]["feeds"][2]["url"]

def get_stations():
    r = requests.get(get_stations_url())
    if r.status_code == 200:
        return r.json()["data"]["stations"]
    else:
        raise RequestError(r.text)

def generate_stations():
    r = requests.get(get_station_status())

    data = {}
    stations = []
    ttl = 0
    version = "2.3"

    if r.status_code == 200:
        raw = r.json()
        ttl = raw["ttl"]
        version = raw["version"]
        data = raw["data"]
        for station in data["stations"]:
            stations.append(Station(station=station))
    else:
        raise RequestError(r.text)

    return stations

STATIONS = get_stations()

DEFAULT_STATION = {
    "station_id": "0", 
    "name": "", 
    "num_bikes_available": 0, 
    "vehicle_types_available": [{"count": 0, "vehicle_type_id": ""}], 
    "num_docks_available": 0, 
    "is_installed": False, 
    "is_renting": True, 
    "is_returning": False, 
    "last_reported": 0
}

class Station:
    station_id: str
    name: str
    num_bikes_available: int
    vehicle_types_available: list[dict[int, str]] # [{ count: 31, vehicle_type_id: "bike" }]
    num_docks_available: int
    is_installed: bool
    is_renting: bool
    is_returning: bool
    last_reported: int
    
    def __init__(self, station: dict = DEFAULT_STATION):
        self.stations = STATIONS
        self.station_id = station.get("station_id", "")
        self.num_bikes_available = station.get("num_bikes_available", 0)
        self.vehicle_types_available = station.get("vehicle_types_available", [{"count": 0, "vehicle_type_id": ""}])
        self.num_docks_available = station.get("num_docks_available", 0)
        self.is_installed = station.get("is_installed", False)
        self.is_renting = station.get("is_renting", True) # ou False ?
        self.is_returning = station.get("is_returning", False) # ou True ?
        self.last_reported = station.get("last_reported", 0)
        self.name = self.get_station_name()

    def __repr__(self):
        return f"Station(\
name={self.name}, station_id={self.station_id!r}, num_bikes_available={self.num_bikes_available}, \
vehicle_types_available={self.vehicle_types_available}, num_docks_available={self.num_docks_available} \
is_installed={self.is_installed}, is_renting={self.is_renting}, is_returning={self.is_returning}, \
last_reported={self.last_reported}\
)"

    @classmethod
    def from_dict(self, station: dict) -> "Station":
        return Station(station)
    
    @classmethod
    def to_dict(self):
        if self and isinstance(self, Station):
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
            }
        else:
            return deepcopy(DEFAULT_STATION)
    
    def get_station_name(self):
        for station in self.stations:
            if station.get("station_id", "0") == self.station_id:
                return station.get("name", "")
        else:
            return ""

class Config:
    """ Classe pour le fichier YAML. """
    def __init__(self, config: dict):
        self._network: dict = config.get("network", {})
        self._data: dict = config.get("data", {})
        self._refresh: dict = config.get("refresh", {})
        self._collect: dict = config.get("collect", {})
        self._alerts: dict = config.get("alerts", {})
        self._dashboard: dict = config.get("dashboard", {})
        self.logging = config.get("logging", {})
        self.level = self.logging.get("level", "INFO")
        self.file = config.get("file", "/velo_ESIA/velo.log")
        self.data = type("DataConfig", (), {"folder": self.folder})()
        self.network_config = type("NetworkConfig", (), {
            "name": self.network_name,
            "gbfs_url": self.gbfs_url,
        })()

    @property
    def network_name(self):
        return self._network.get("name", "")

    @property
    def collect_interval(self):
        return self._collect.get("interval_seconds", 120)
    
    @property
    def folder(self):
        return self._data.get("folder", "/velo_ESIA/")
        
    @property
    def network(self):
        return self._network.get("name", "")
    
    @property
    def gbfs_url(self):
        return self._network.get("gbfs_url", "")
    
    @property
    def interval_seconds(self):
        return self._collect.get("interval_seconds", 120)
    
    @property
    def max_age_days(self):
        return self._refresh.get("max_age_days", 7)
    
    @property
    def low_bikes(self):
        return self._alerts.get("low_bikes", 2)
    
    @property
    def low_docks(self):
        return self._alerts.get("low_docks", 2)
        
    @property
    def refresh_seconds(self):
        return self._dashboard.get("refresh_seconds", 60)

    # setters
    def set_something(self, param, *args, **kwargs) -> Any:
        ...
        
        
    # Pour modifier le YAML
    def edit(self, param, *args, **kwargs) -> Any:
        ...
