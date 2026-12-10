"""Tests de la CLI (argparse, routage, gestion d'erreurs) et des commandes actives."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from velo_esia import cli
from velo_esia.cli import main
from velo_esia.commands import (
    alerts_cmd,
    collect_cmd,
    dashboard_cmd,
    favorites_cmd,
    history_cmd,
    init_cmd,
    query_cmd,
    refresh_cmd,
    station_cmd,
    status_cmd,
)
from velo_esia.config import Config
from velo_esia.errors import VeloError


def test_cli_without_subcommand_exits_with_2() -> None:
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2


def test_init_force_overwrites_existing_config(
    velo_env: Path,
    monkeypatch: pytest.MonkeyPatch,
    mock_gbfs: dict[str, dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    cfg = velo_env / "config.yaml"
    cfg.write_text("alerts:\n  low_bikes: 99\n", encoding="utf-8")
    # Force le dossier de données par défaut dans tmp_path pour éviter d'écrire hors du dossier de test
    monkeypatch.setitem(
        __import__("velo_esia.config", fromlist=["DEFAULTS"]).DEFAULTS["data"],
        "folder",
        str(velo_env / "default_data"),
    )
    mock_gbfs["https://media.ilevia.fr/opendata/gbfs.json"] = mock_gbfs[
        "https://example.test/gbfs.json"
    ]

    assert main(["init", "--force"]) == 0
    out = capsys.readouterr().out
    assert "Configuration créée" in out
    assert "low_bikes: 2" in cfg.read_text(encoding="utf-8")


def test_init_with_corrupted_existing_config_returns_1(
    velo_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (velo_env / "config.yaml").write_text("collect:\n  interval_seconds: 5\n", encoding="utf-8")
    assert main(["init"]) == 1
    err = capsys.readouterr().err
    assert "Erreur :" in err
    assert "collect.interval_seconds" in err
    assert "Traceback" not in err


def test_refresh_saves_all_three_static_files(
    sample_config: Config,
    mock_gbfs: dict[str, dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["refresh"]) == 0
    out = capsys.readouterr().out
    assert "Données mises à jour" in out
    assert "3 stations" in out

    saved_dir = sample_config.folder / "vlille"
    for name in ("system_information", "station_information", "vehicle_types"):
        assert (saved_dir / f"{name}.json").is_file()
    info = json.loads((saved_dir / "station_information.json").read_text(encoding="utf-8"))
    assert len(info["data"]["stations"]) == 3


def test_keyboard_interrupt_returns_130(
    velo_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _interrupt(_args: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(refresh_cmd, "run", _interrupt)
    assert main(["refresh"]) == 130


def test_velo_error_returns_1_without_traceback(
    velo_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def _fail(_args: Any) -> None:
        raise VeloError("problème métier simulé")

    monkeypatch.setattr(init_cmd, "run", _fail)
    assert main(["init"]) == 1
    err = capsys.readouterr().err
    assert "Erreur : problème métier simulé" in err
    assert "Traceback" not in err


def test_cli_configures_logging_once_and_creates_log_file(
    sample_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    setup_logging = cli.setup_logging

    def track_setup(level, path):
        calls.append((level, path))
        setup_logging(level, path)

    monkeypatch.setattr(cli, "setup_logging", track_setup)
    monkeypatch.setattr(refresh_cmd, "run", lambda args: None)

    assert main(["refresh"]) == 0
    assert calls == [(sample_config.log_level, sample_config.folder / "velo.log")]
    assert (sample_config.folder / "velo.log").is_file()


@pytest.mark.parametrize(
    "argv",
    [
        ["init"],
        ["refresh"],
        ["status"],
        ["station", "list"],
        ["station", "search", "gare"],
        ["favorites"],
        ["favorites", "add", "42"],
        ["favorites", "remove", "42"],
        ["alerts", "--low-bikes", "3", "--low-docks", "1"],
        ["dashboard", "--refresh", "60"],
        ["collect", "--interval", "120", "--once"],
        ["collect", "--duration", "2h"],
        ["collect", "--until", "2026-12-31 23:59"],
        ["history", "--from", "2026-11-01", "--to", "2026-11-30"],
        [
            "query",
            "--metric",
            "avg_bikes",
            "empty_rate",
            "--days",
            "weekdays",
            "--hours",
            "7-9",
            "--by",
            "station",
            "--top",
            "5",
        ],
    ],
)
def test_cli_accepts_valid_arguments_for_all_commands(
    argv: list[str],
    sample_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vérifie que chaque commande valide est routée vers son implémentation."""
    commands = {
        "alerts": alerts_cmd,
        "collect": collect_cmd,
        "dashboard": dashboard_cmd,
        "favorites": favorites_cmd,
        "history": history_cmd,
        "init": init_cmd,
        "query": query_cmd,
        "refresh": refresh_cmd,
        "station": station_cmd,
        "status": status_cmd,
    }
    calls = []
    monkeypatch.setattr(commands[argv[0]], "run", lambda args: calls.append(args))

    assert main(argv) == 0
    assert len(calls) == 1
    assert calls[0].commande == argv[0]


@pytest.mark.parametrize(
    "bad_argv",
    [
        ["station"],  # action obligatoire (search ou list)
        ["favorites", "unknown", "42"],  # action invalide
        ["collect", "--once", "--duration", "1h"],  # options mutuellement exclusives
        ["collect", "--duration", "1h", "--until", "2026-12-31 23:00"],
        ["query"],  # --metric obligatoire
        ["query", "--metric", "inconnue"],  # métrique invalide
        ["query", "--metric", "avg_bikes", "--by", "annee"],  # groupe invalide
    ],
)
def test_cli_rejects_invalid_arguments(bad_argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(bad_argv)
    assert exc.value.code == 2
