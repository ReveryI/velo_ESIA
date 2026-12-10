from __future__ import annotations

from datetime import datetime
from io import StringIO
from pathlib import Path

from rich.console import Console

from velo_esia.cli import main
from velo_esia.commands import (
    alerts_cmd,
    collect_cmd,
    dashboard_cmd,
    favorites_cmd,
    history_cmd,
    status_cmd,
)
from velo_esia.config import Config
from velo_esia.models import Snapshot as LiveSnapshot
from velo_esia.models import Station
from velo_esia.storage import (
    append_snapshot,
    history_dir,
    last_recorded_timestamp,
    load_favorites,
    network_dir,
    save_static_feeds,
)


def _station(
    station_id: str,
    *,
    name: str,
    bikes: int = 5,
    docks: int = 5,
    timestamp: datetime,
) -> Station:
    return Station.from_dict(
        {
            "station_id": station_id,
            "num_bikes_available": bikes,
            "num_docks_available": docks,
            "is_installed": 1,
            "is_renting": 1,
            "is_returning": 1,
        },
        name=name,
        timestamp=timestamp,
        last_reported=timestamp,
    )


def _network_files(config: Config) -> Path:
    directory = network_dir(config.folder, config.network_name)
    save_static_feeds(
        directory,
        {
            "system_information": {"data": {}},
            "station_information": {
                "data": {
                    "stations": [
                        {
                            "station_id": "42",
                            "name": "Gare Lille Flandres",
                            "lat": 50.63,
                            "lon": 3.07,
                        }
                    ]
                }
            },
            "vehicle_types": {"data": {}},
        },
    )
    return directory


def _print(renderable) -> str:
    output = StringIO()
    Console(file=output, width=120, color_system=None).print(renderable)
    return output.getvalue()


def test_alerts_command_displays_no_alerts(
    sample_config: Config, monkeypatch, capsys
) -> None:
    directory = _network_files(sample_config)
    now = datetime.now().astimezone().replace(microsecond=0)
    snapshot = LiveSnapshot(now, [_station("42", name="Gare", timestamp=now)])
    monkeypatch.setattr(alerts_cmd, "fetch_snapshot", lambda url, names: snapshot)

    assert main(["alerts"]) == 0
    assert "Aucune alerte." in capsys.readouterr().out
    assert (directory / "station_information.json").is_file()


def test_favorites_add_show_and_remove(
    sample_config: Config, monkeypatch, capsys
) -> None:
    directory = _network_files(sample_config)
    now = datetime.now().astimezone().replace(microsecond=0)
    snapshot = LiveSnapshot(now, [_station("42", name="Gare Lille Flandres", timestamp=now)])
    monkeypatch.setattr(favorites_cmd, "fetch_snapshot", lambda url, names: snapshot)

    assert main(["favorites", "add", "42"]) == 0
    assert load_favorites(directory) == ["42"]
    assert main(["favorites"]) == 0
    assert "Gare Lille Flandres" in capsys.readouterr().out
    assert main(["favorites", "remove", "42"]) == 0
    assert load_favorites(directory) == []


def test_dashboard_renders_favorite_changes(
    sample_config: Config, monkeypatch
) -> None:
    directory = _network_files(sample_config)
    now = datetime.now().astimezone().replace(microsecond=0)
    previous = LiveSnapshot(
        now,
        [_station("42", name="Gare", bikes=3, docks=4, timestamp=now)],
    )
    current = LiveSnapshot(
        now,
        [_station("42", name="Gare", bikes=8, docks=2, timestamp=now)],
    )
    monkeypatch.setattr(dashboard_cmd, "fetch_snapshot", lambda url, names: current)
    monkeypatch.setattr(dashboard_cmd, "load_favorites", lambda path: ["42"])
    state = dashboard_cmd._State(snapshot=previous, favorites=["42"])

    dashboard_cmd._refresh_state(
        state, sample_config, directory, {"42": "Gare Lille Flandres"}
    )
    body = dashboard_cmd._build_body(
        state, sample_config, {"42": "Gare Lille Flandres"}
    )

    rendered = _print(body)
    assert "8 (+5)" in rendered
    assert "2 (-2)" in rendered


def test_collect_ignores_corrupted_last_csv_line(
    sample_config: Config, monkeypatch
) -> None:
    directory = _network_files(sample_config)
    now = datetime.now().astimezone().replace(microsecond=0)
    snapshot = LiveSnapshot(now, [_station("42", name="Gare", timestamp=now)])
    history = history_dir(directory)
    path = append_snapshot(history, snapshot)
    with path.open("a", encoding="utf-8") as file:
        file.write("ligne corrompue\n")
    monkeypatch.setattr(collect_cmd, "fetch_snapshot", lambda url, names: snapshot)
    monkeypatch.setattr(collect_cmd.display, "say", lambda message: None)
    monkeypatch.setattr(collect_cmd.display, "show", lambda renderable: None)

    assert main(["collect", "--once"]) == 0
    assert last_recorded_timestamp(history) == snapshot.last_updated
    assert len(history_cmd.load_history(directory)) == 1


def test_status_command_displays_snapshot(
    sample_config: Config, monkeypatch, capsys
) -> None:
    now = datetime.now().astimezone().replace(microsecond=0)
    station = status_cmd.StationStatus(
        now, "42", 4, 6, True, True, True, now
    )
    snapshot = status_cmd.Snapshot(now, [station])
    _network_files(sample_config)
    monkeypatch.setattr(status_cmd, "get_snapshot", lambda url: snapshot)

    assert main(["status"]) == 0
    output = capsys.readouterr().out
    assert "V'Lille" in output
    assert "en service 1 / 1" in output


def test_station_command_searches_local_station_data(
    sample_config: Config, capsys
) -> None:
    _network_files(sample_config)

    assert main(["station", "search", "gare"]) == 0
    output = capsys.readouterr().out
    assert "Gare Lille Flandres" in output
    assert "42" in output


def test_history_and_query_commands_use_collected_data(
    sample_config: Config, capsys
) -> None:
    directory = _network_files(sample_config)
    now = datetime.now().astimezone().replace(microsecond=0)
    snapshot = LiveSnapshot(now, [_station("42", name="Gare", bikes=4, timestamp=now)])
    append_snapshot(history_dir(directory), snapshot)

    assert main(["history"]) == 0
    assert "1 périodes, 1 relevés" in capsys.readouterr().out
    assert main(["query", "--metric", "avg_bikes", "--date", now.date().isoformat()]) == 0
    output = capsys.readouterr().out
    assert "Données :" in output
    assert "4.0" in output
