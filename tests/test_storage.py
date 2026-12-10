"""Tests du stockage local (dossiers de réseau et sauvegarde atomique des JSON)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from velo_esia.errors import DataError
from velo_esia.storage import network_dir, save_static_feeds


@pytest.mark.parametrize(
    ("network_name", "expected_slug"),
    [
        ("V'Lille", "vlille"),
        ("Velib Metropole!", "velibmetropole"),
        ("Réseau 42", "rseau42"),
        ("!!!", "reseau"),
        ("", "reseau"),
    ],
)
def test_network_dir_slugification(
    tmp_path: Path, network_name: str, expected_slug: str
) -> None:
    assert network_dir(tmp_path, network_name) == tmp_path / expected_slug


def test_save_static_feeds_writes_json_and_history_dir(tmp_path: Path) -> None:
    target_dir = tmp_path / "vlille"
    feeds = {
        "system_information": {"data": {"name": "V'Lille"}},
        "station_information": {"data": {"stations": [{"station_id": "12", "name": "Solférino"}]}},
        "vehicle_types": {"data": {"vehicle_types": []}},
    }

    save_static_feeds(target_dir, feeds)

    assert (target_dir / "history").is_dir()
    assert list(target_dir.glob("*.tmp")) == []
    for name, expected in feeds.items():
        path = target_dir / f"{name}.json"
        assert path.is_file()
        raw_text = path.read_text(encoding="utf-8")
        assert json.loads(raw_text) == expected
    # ensure_ascii=False préserve les accents en UTF-8
    assert "Solférino" in (target_dir / "station_information.json").read_text(encoding="utf-8")


def test_save_static_feeds_overwrites_existing_files(tmp_path: Path) -> None:
    target_dir = tmp_path / "vlille"
    save_static_feeds(target_dir, {"system_information": {"data": {"v": 1}}})
    save_static_feeds(target_dir, {"system_information": {"data": {"v": 2}}})

    saved = json.loads((target_dir / "system_information.json").read_text(encoding="utf-8"))
    assert saved == {"data": {"v": 2}}


def test_save_static_feeds_os_error_raises_data_error(tmp_path: Path) -> None:
    # Un fichier ordinaire ne peut pas servir de dossier parent
    blocking_file = tmp_path / "pas_un_dossier"
    blocking_file.write_text("x", encoding="utf-8")

    with pytest.raises(DataError, match="Impossible d'écrire"):
        save_static_feeds(blocking_file, {"system_information": {"data": {}}})
