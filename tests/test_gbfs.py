"""Tests du module gbfs (appels HTTP simulés, aucun accès réseau réel)."""

from __future__ import annotations

from typing import Any

import pytest
import requests

from velo_esia import gbfs
from velo_esia.errors import DataError, NetworkError


class _FakeResponse:
    """Fausse réponse requests.Response pour tester get_json sans réseau."""

    def __init__(
        self,
        payload: Any = None,
        *,
        status_error: Exception | None = None,
        json_error: Exception | None = None,
    ) -> None:
        self._payload = payload
        self._status_error = status_error
        self._json_error = json_error

    def raise_for_status(self) -> None:
        if self._status_error is not None:
            raise self._status_error

    def json(self) -> Any:
        if self._json_error is not None:
            raise self._json_error
        return self._payload


def test_get_json_success(monkeypatch: pytest.MonkeyPatch) -> None:
    expected = {"data": {"stations": []}}

    def fake_get(url: str, timeout: int) -> _FakeResponse:
        assert timeout == 10
        return _FakeResponse(expected)

    monkeypatch.setattr(gbfs.requests, "get", fake_get)
    assert gbfs.get_json("https://example.test/ok.json") == expected


def test_get_json_network_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(url: str, timeout: int) -> _FakeResponse:
        raise requests.ConnectionError("serveur injoignable")

    monkeypatch.setattr(gbfs.requests, "get", fake_get)
    with pytest.raises(NetworkError, match="Réseau indisponible"):
        gbfs.get_json("https://example.test/down.json")


def test_get_json_http_status_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(url: str, timeout: int) -> _FakeResponse:
        return _FakeResponse(status_error=requests.HTTPError("404 Not Found"))

    monkeypatch.setattr(gbfs.requests, "get", fake_get)
    with pytest.raises(NetworkError, match="Réseau indisponible"):
        gbfs.get_json("https://example.test/404.json")


def test_get_json_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(url: str, timeout: int) -> _FakeResponse:
        return _FakeResponse(json_error=ValueError("not json"))

    monkeypatch.setattr(gbfs.requests, "get", fake_get)
    with pytest.raises(DataError, match="pas du JSON"):
        gbfs.get_json("https://example.test/bad.json")


@pytest.mark.parametrize("payload", [[1, 2, 3], {"version": "2.3"}, "texte"])
def test_get_json_missing_data_field(monkeypatch: pytest.MonkeyPatch, payload: Any) -> None:
    monkeypatch.setattr(gbfs.requests, "get", lambda url, timeout: _FakeResponse(payload))
    with pytest.raises(DataError, match="data"):
        gbfs.get_json("https://example.test/nodata.json")


def test_download_static_feeds_discovers_all_feeds(
    mock_gbfs: dict[str, dict[str, Any]],
) -> None:
    feeds = gbfs.download_static_feeds("https://example.test/gbfs.json")
    assert tuple(feeds.keys()) == gbfs.STATIC_FEEDS
    assert len(feeds["station_information"]["data"]["stations"]) == 3


def test_download_static_feeds_invalid_catalog(
    mock_gbfs: dict[str, dict[str, Any]],
) -> None:
    mock_gbfs["https://example.test/gbfs.json"] = {"data": {"fr": "pas_un_dict"}}
    with pytest.raises(DataError, match=r"gbfs\.json invalide"):
        gbfs.download_static_feeds("https://example.test/gbfs.json")


def test_download_static_feeds_missing_required_feed(
    mock_gbfs: dict[str, dict[str, Any]],
) -> None:
    mock_gbfs["https://example.test/gbfs.json"] = {
        "data": {
            "fr": {
                "feeds": [
                    {"name": "system_information", "url": "https://example.test/system_information.json"},
                ]
            }
        }
    }
    with pytest.raises(DataError, match="station_information"):
        gbfs.download_static_feeds("https://example.test/gbfs.json")


def test_count_stations_ok(mock_gbfs: dict[str, dict[str, Any]]) -> None:
    feeds = gbfs.download_static_feeds("https://example.test/gbfs.json")
    assert gbfs.count_stations(feeds) == 3


def test_fetch_snapshot_skips_invalid_station_with_warning(
    mock_gbfs: dict[str, dict[str, Any]], caplog: pytest.LogCaptureFixture
) -> None:
    mock_gbfs["https://example.test/station_status.json"] = {
        "last_updated": 1_700_000_000,
        "data": {
            "stations": [
                {
                    "station_id": "42",
                    "num_bikes_available": 3,
                    "num_docks_available": 4,
                    "is_installed": 1,
                    "is_renting": 1,
                    "is_returning": 1,
                    "last_reported": 1_700_000_000,
                },
                {
                    "station_id": "43",
                    "num_bikes_available": 2,
                    "num_docks_available": 4,
                    "is_installed": 1,
                    "is_renting": 1,
                    "is_returning": 1,
                },
            ]
        },
    }

    snapshot = gbfs.fetch_snapshot(
        "https://example.test/gbfs.json", {"42": "Vauban"}
    )

    assert [station.station_id for station in snapshot.stations] == ["42"]
    assert snapshot.stations[0].name == "Vauban"
    assert "Station 43 invalide et ignorée" in caplog.text


@pytest.mark.parametrize(
    "bad_feeds",
    [
        {},
        {"station_information": {"data": {}}},
        {"station_information": {"data": {"stations": None}}},
    ],
)
def test_count_stations_invalid(bad_feeds: dict[str, Any]) -> None:
    with pytest.raises(DataError, match="station_information invalide"):
        gbfs.count_stations(bad_feeds)
