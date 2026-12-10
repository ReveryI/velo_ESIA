"""Tests de la configuration du module logging (console, fichier et pause)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from velo_esia.logging_utils import (
    FrenchFormatter,
    console_logging_paused,
    setup_logging,
)


@pytest.fixture(autouse=True)
def _restore_root_logger() -> None:
    """Nettoie les handlers ajoutés au logger racine après chaque test."""
    root = logging.getLogger()
    old_handlers = list(root.handlers)
    old_level = root.level
    try:
        yield
    finally:
        for handler in root.handlers:
            if handler not in old_handlers:
                handler.close()
        root.handlers[:] = old_handlers
        root.setLevel(old_level)


@pytest.mark.parametrize(
    ("level", "expected_prefix"),
    [
        (logging.DEBUG, "Débogage"),
        (logging.INFO, "Info"),
        (logging.WARNING, "Avertissement"),
        (logging.ERROR, "Erreur"),
        (logging.CRITICAL, "Erreur critique"),
    ],
)
def test_french_formatter_translates_levels(level: int, expected_prefix: str) -> None:
    formatter = FrenchFormatter()
    record = logging.LogRecord("velo_esia", level, __file__, 1, "message test", (), None)
    assert formatter.format(record) == f"{expected_prefix} : message test"


def test_setup_logging_no_duplicate_handlers_and_silences_http() -> None:
    setup_logging("INFO")
    setup_logging("INFO")

    root = logging.getLogger()
    stream_handlers = [h for h in root.handlers if type(h) is logging.StreamHandler]
    assert len(stream_handlers) == 1
    assert stream_handlers[0].level == logging.WARNING

    for noisy in ("httpx", "httpcore", "urllib3"):
        assert logging.getLogger(noisy).level == logging.WARNING


def test_setup_logging_respects_higher_console_level() -> None:
    setup_logging("ERROR")
    root = logging.getLogger()
    stream_handlers = [h for h in root.handlers if type(h) is logging.StreamHandler]
    assert stream_handlers[0].level == logging.ERROR


def test_setup_logging_writes_debug_to_file_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log_file = tmp_path / "logs" / "velo.log"
    setup_logging("INFO", log_file=log_file)

    logger = logging.getLogger("velo_esia.test")
    logger.debug("trace détaillée")
    logger.warning("attention réseau")

    err = capsys.readouterr().err
    assert "trace détaillée" not in err
    assert "Avertissement : attention réseau" in err

    content = log_file.read_text(encoding="utf-8")
    assert "DEBUG" in content and "trace détaillée" in content
    assert "WARNING" in content and "attention réseau" in content


def test_setup_logging_unwritable_file_warns_without_crashing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Un dossier ne peut pas être ouvert en écriture comme fichier de log
    log_dir = tmp_path / "dossier_existant"
    log_dir.mkdir()

    setup_logging("INFO", log_file=log_dir)
    err = capsys.readouterr().err
    assert "Impossible d'écrire le journal" in err


def test_console_logging_paused_suspends_console_and_restores(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log_file = tmp_path / "velo.log"
    setup_logging("INFO", log_file=log_file)
    logger = logging.getLogger("velo_esia.dashboard")

    with console_logging_paused():
        logger.warning("pendant la pause")

    assert "pendant la pause" not in capsys.readouterr().err
    assert "pendant la pause" in log_file.read_text(encoding="utf-8")

    logger.warning("après la pause")
    assert "Avertissement : après la pause" in capsys.readouterr().err


def test_console_logging_paused_restores_even_on_exception() -> None:
    setup_logging("INFO")
    root = logging.getLogger()
    console = next(h for h in root.handlers if type(h) is logging.StreamHandler)
    before = console.level

    with pytest.raises(RuntimeError), console_logging_paused():
        assert console.level > logging.CRITICAL
        raise RuntimeError("boom")

    assert console.level == before
