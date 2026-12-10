"""Tests des fonctions de calcul exposées par velo_esia.analytics."""

from datetime import datetime, timedelta

import pytest

from velo_esia import analytics
from velo_esia.errors import DataError


def station(
    station_id: str,
    bikes: int,
    docks: int,
    *,
    installed: bool = True,
    renting: bool = True,
    returning: bool = True,
    name: str = "",
    timestamp: datetime | None = None,
) -> dict[str, object]:
    return {
        "station_id": station_id,
        "name": name,
        "num_bikes_available": bikes,
        "num_docks_available": docks,
        "is_installed": installed,
        "is_renting": renting,
        "is_returning": returning,
        "timestamp": timestamp,
    }


@pytest.mark.parametrize(
    ("bikes", "docks", "active", "expected"),
    [
        (5, 5, False, "hors service"),
        (0, 10, True, "vide"),
        (2, 10, True, "vide"),
        (10, 0, True, "pleine"),
        (10, 1, True, "pleine"),
        (10, 10, True, "normal"),
    ],
)
def test_station_state(bikes: int, docks: int, active: bool, expected: str) -> None:
    row = station("1", bikes, docks, installed=active)
    assert analytics.station_state(row, 2, 2) == expected


def test_summarize() -> None:
    stations = [
        station("1", 0, 10),
        station("2", 10, 0),
        station("3", 5, 5, installed=False),
    ]

    summary = analytics.summarize(stations)

    assert summary == {
        "total": 3,
        "active": 2,
        "inactive": 1,
        "empty": 1,
        "full": 1,
        "bikes": 10,
        "docks": 10,
        "fill_rate": 50,
    }


def test_compute_alerts_excludes_out_of_service_from_capacity_alerts() -> None:
    stations = [
        station("1", 0, 0, renting=False),
        station("2", 1, 9),
        station("3", 9, 1),
    ]

    alerts = analytics.compute_alerts(stations, 2, 2)

    assert [row["station_id"] for row in alerts["inactive"]] == ["1"]
    assert [row["station_id"] for row in alerts["empty"]] == ["2"]
    assert [row["station_id"] for row in alerts["full"]] == ["3"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("gare", [("43", "Gare Lille Flandres"), ("44", "Gare Lille Europe")]),
        ("flandres", [("43", "Gare Lille Flandres")]),
        ("solferino", [("12", "Solférino")]),
        ("ille", [("43", "Gare Lille Flandres"), ("44", "Gare Lille Europe")]),
    ],
)
def test_search_normalizes_accents_and_uses_regex(query: str, expected: list[tuple[str, str]]) -> None:
    stations = [
        station("43", 0, 0, name="Gare Lille Flandres"),
        station("44", 0, 0, name="Gare Lille Europe"),
        station("12", 0, 0, name="Solférino"),
    ]

    assert analytics.search_stations(stations, query) == expected


def test_search_rejects_invalid_regular_expression() -> None:
    with pytest.raises(DataError, match="Expression régulière invalide"):
        analytics.search_stations([], "[")


def test_get_periods_splits_on_large_gaps() -> None:
    t0 = datetime(2026, 11, 18, 7, 0)
    snapshots = [
        station("1", 1, 1, timestamp=t0),
        station("1", 1, 1, timestamp=t0 + timedelta(minutes=2)),
        station("1", 1, 1, timestamp=t0 + timedelta(minutes=4)),
        station("1", 1, 1, timestamp=t0 + timedelta(minutes=15)),
    ]

    periods = analytics.get_periods(snapshots, 120)

    assert len(periods) == 2
    assert periods[0] == snapshots[:3]
    assert periods[1] == snapshots[3:]


def test_calculate_metrics_and_group_data() -> None:
    t0 = datetime(2026, 11, 18, 7, 0)
    rows = [
        station("61", 0, 14, timestamp=t0),
        station("61", 2, 12, timestamp=t0 + timedelta(minutes=2)),
        station("12", 5, 15, timestamp=t0),
    ]

    metrics = analytics.calculate_metrics(rows)
    assert metrics == {
        "avg_bikes": 7 / 3,
        "avg_docks": 41 / 3,
        "empty_rate": 100 / 3,
        "full_rate": 0,
    }
    assert list(analytics.group_data(rows, "station")) == ["61", "12"]
    assert analytics.group_data(rows, "hour") == {7: rows}


def test_unknown_stations_and_favorites() -> None:
    current = [station("42", 3, 17, name="Vauban")]
    previous = [station("42", 1, 19, name="Vauban")]

    assert analytics.unknown_stations(["42", "99", "99"], {"42": "Vauban"}) == ["99"]
    assert analytics.favorite_rows(
        ["42", "99"],
        current,
        {"42": "Nom préféré"},
        low_bikes=2,
        low_docks=2,
        previous=previous,
    ) == [
        {
            "station_id": "42",
            "name": "Nom préféré",
            "bikes": 3,
            "docks": 17,
            "state": "normal",
            "delta_bikes": 2,
            "delta_docks": -2,
        }
    ]