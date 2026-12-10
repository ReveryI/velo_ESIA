"""Fixtures et jeux de données factices partagés entre les tests (aucun appel réseau)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from velo_esia import gbfs
from velo_esia.config import DEFAULTS, Config, load_config

FAKE_GBFS_URL = "https://example.test/gbfs.json"

FAKE_GBFS_CATALOG: dict[str, Any] = {
    "version": "2.3",
    "last_updated": 1700000000,
    "data": {
        "fr": {
            "feeds": [
                {"name": "system_information", "url": "https://example.test/system_information.json"},
                {"name": "station_information", "url": "https://example.test/station_information.json"},
                {"name": "station_status", "url": "https://example.test/station_status.json"},
                {"name": "vehicle_types", "url": "https://example.test/vehicle_types.json"},
            ]
        }
    },
}

FAKE_SYSTEM_INFO: dict[str, Any] = {
    "last_updated": 1700000000,
    "data": {"system_id": "v_lille", "name": "V'Lille", "timezone": "Europe/Paris"},
}

FAKE_STATION_INFO: dict[str, Any] = {
    "last_updated": 1700000000,
    "data": {
        "stations": [
            {"station_id": "42", "name": "Vauban", "capacity": 20},
            {"station_id": "43", "name": "Gare Lille Flandres", "capacity": 40},
            {"station_id": "12", "name": "Solférino", "capacity": 18},
        ]
    },
}

FAKE_VEHICLE_TYPES: dict[str, Any] = {
    "last_updated": 1700000000,
    "data": {"vehicle_types": [{"vehicle_type_id": "bike", "form_factor": "bicycle"}]},
}


@pytest.fixture
def fake_feeds() -> dict[str, dict[str, Any]]:
    """Copie fraîche des flux GBFS factices, modifiable dans chaque test."""
    return {
        FAKE_GBFS_URL: dict(FAKE_GBFS_CATALOG),
        "https://example.test/system_information.json": dict(FAKE_SYSTEM_INFO),
        "https://example.test/station_information.json": dict(FAKE_STATION_INFO),
        "https://example.test/vehicle_types.json": dict(FAKE_VEHICLE_TYPES),
    }


@pytest.fixture
def mock_gbfs(
    monkeypatch: pytest.MonkeyPatch, fake_feeds: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Remplace gbfs.get_json pour simuler l'API GBFS sans accès réseau."""

    def _fake_get_json(url: str) -> dict[str, Any]:
        if url not in fake_feeds:
            raise gbfs.NetworkError(f"URL simulée injoignable : {url}")
        return fake_feeds[url]

    monkeypatch.setattr(gbfs, "get_json", _fake_get_json)
    return fake_feeds


@pytest.fixture
def velo_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isole VELO_CONFIG dans un dossier temporaire."""
    monkeypatch.setenv("VELO_CONFIG", str(tmp_path / "config.yaml"))
    monkeypatch.setitem(DEFAULTS["data"], "folder", str(tmp_path / "default_data"))
    return tmp_path


@pytest.fixture
def sample_config(velo_env: Path) -> Config:
    """Crée un config.yaml temporaire pointant vers FAKE_GBFS_URL et le charge."""
    cfg_path = velo_env / "config.yaml"
    cfg_path.write_text(
        f"network:\n"
        f"  name: V'Lille\n"
        f"  gbfs_url: {FAKE_GBFS_URL}\n"
        f"data:\n"
        f"  folder: {(velo_env / 'data').as_posix()}\n",
        encoding="utf-8",
    )
    return load_config(cfg_path)
