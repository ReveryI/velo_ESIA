"""Tests de velo init et velo refresh (API simulée, aucun appel réseau)."""

import json

import pytest

from velo_esia import gbfs
from velo_esia.cli import main

GBFS = {"data": {"fr": {"feeds": [
    {"name": "system_information", "url": "http://x/system_information.json"},
    {"name": "station_information", "url": "http://x/station_information.json"},
    {"name": "vehicle_types", "url": "http://x/vehicle_types.json"},
]}}}
STATIONS = {"data": {"stations": [{"station_id": "1", "name": "Gare"}, {"station_id": "2", "name": "Rihour"}]}}


def fake_get_json(url: str) -> dict:
    if url.endswith("gbfs.json"):
        return GBFS
    if "station_information" in url:
        return STATIONS
    return {"data": {}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Config et données dans un dossier temporaire."""
    monkeypatch.setenv("VELO_CONFIG", str(tmp_path / "config.yaml"))
    return tmp_path


def write_config(tmp_path):
    (tmp_path / "config.yaml").write_text(
        f"data:\n  folder: {(tmp_path / 'data').as_posix()}\n", encoding="utf-8"
    )


def test_init_downloads_and_saves(env, monkeypatch, capsys):
    monkeypatch.setattr(gbfs, "get_json", fake_get_json)
    write_config(env)
    assert main(["init"]) == 0
    out = capsys.readouterr().out
    assert "OK (2 stations)" in out
    saved = env / "data" / "vlille"
    assert (saved / "history").is_dir()
    assert json.loads((saved / "station_information.json").read_text(encoding="utf-8")) == STATIONS


def test_init_network_failure_is_a_warning(env, monkeypatch, capsys):
    def down(url):
        raise gbfs.NetworkError("hors ligne")

    monkeypatch.setattr(gbfs, "get_json", down)
    write_config(env)
    assert main(["init"]) == 0  # avertissement, pas une erreur
    assert "Avertissement" in capsys.readouterr().out
    assert (env / "data").is_dir()  # dossier créé malgré tout


def test_init_keeps_existing_config_without_force(env, monkeypatch, capsys):
    monkeypatch.setattr(gbfs, "get_json", fake_get_json)
    write_config(env)
    main(["init"])
    assert "conservée" in capsys.readouterr().out


def test_refresh_without_config_is_a_clean_error(env, capsys):
    assert main(["refresh"]) == 1
    assert "velo init" in capsys.readouterr().err


def test_refresh_ok(env, monkeypatch, capsys):
    monkeypatch.setattr(gbfs, "get_json", fake_get_json)
    write_config(env)
    assert main(["refresh"]) == 0
    assert "2 stations" in capsys.readouterr().out


def test_refresh_network_error_gives_exit_code_1(env, monkeypatch, capsys):
    def down(url):
        raise gbfs.NetworkError("hors ligne")

    monkeypatch.setattr(gbfs, "get_json", down)
    write_config(env)
    assert main(["refresh"]) == 1
    assert "Erreur" in capsys.readouterr().err


def test_unimplemented_command_is_clean_error(env, capsys):
    assert main(["status"]) == 1
    assert "pas encore" in capsys.readouterr().err