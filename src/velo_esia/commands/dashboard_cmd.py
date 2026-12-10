"""Commande velo dashboard : tableau de bord du réseau, mis à jour en continu.

Le tableau de bord ne recalcule rien lui-même : il réutilise les fonctions de
velo status (summarize), velo favorites (favorite_rows) et velo alerts
(compute_alerts), ainsi que leur affichage (display).
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass, field
from pathlib import Path
from time import sleep

from rich.console import Group, RenderableType
from rich.live import Live

from velo_esia import display
from velo_esia.analytics import (
    compute_alerts,
    favorite_rows,
    summarize,
    unknown_stations,
)
from velo_esia.config import MIN_DASHBOARD_REFRESH, Config, load_config, pick
from velo_esia.errors import DataError, NetworkError, VeloError
from velo_esia.gbfs import fetch_snapshot
from velo_esia.logging_utils import console_logging_paused
from velo_esia.models import Snapshot
from velo_esia.storage import load_favorites, load_station_names, network_dir

logger = logging.getLogger(__name__)


@dataclass
class _State:
    """Données affichées : dernier relevé, relevé précédent, favoris, dernière erreur."""

    snapshot: Snapshot | None = None
    previous: Snapshot | None = None
    favorites: list[str] = field(default_factory=list)
    error: str | None = None


def _refresh_state(
    state: _State, config: Config, directory: Path, names: dict[str, str]
) -> None:
    """Télécharge un nouveau relevé.

    En cas d'erreur, les dernières données sont conservées et l'erreur est
    signalée dans l'en-tête ; seule la toute première lecture échoue pour de bon.
    """
    try:
        snapshot = fetch_snapshot(config.gbfs_url, names)
        favorites = load_favorites(directory)  # relu : un ajout fait ailleurs apparaît
    except (NetworkError, DataError) as exc:
        if state.snapshot is None:
            raise
        state.error = str(exc)
        logger.warning("Mise à jour du tableau de bord impossible : %s", exc)
        return
    state.error = None
    state.previous = state.snapshot
    state.snapshot = snapshot
    state.favorites = favorites


def _build_body(state: _State, config: Config, names: dict[str, str]) -> RenderableType:
    """Construit le corps de l'écran (calculé une fois par mise à jour)."""
    assert state.snapshot is not None
    stations = state.snapshot.stations
    previous = state.previous.stations if state.previous else None
    return display.render_dashboard_body(
        summarize(stations),
        favorite_rows(
            state.favorites, stations, names, config.low_bikes, config.low_docks, previous
        ),
        compute_alerts(stations, config.low_bikes, config.low_docks),
        names,
    )


def _header(
    state: _State, config: Config, remaining: int, refreshing: bool = False
) -> RenderableType:
    """En-tête de l'écran (change chaque seconde : compte à rebours)."""
    assert state.snapshot is not None
    return display.render_dashboard_header(
        config.network_name, state.snapshot.last_updated, remaining, refreshing, state.error
    )


def run(args: argparse.Namespace) -> None:
    """Affiche le tableau de bord jusqu'à Ctrl+C."""
    config = load_config()
    refresh = pick(args.refresh, config.refresh_seconds)
    if refresh < MIN_DASHBOARD_REFRESH:
        raise VeloError(
            f"--refresh doit valoir au moins {MIN_DASHBOARD_REFRESH} secondes (reçu : {refresh})"
        )

    directory = network_dir(config.folder, config.network_name)
    names = load_station_names(directory)

    state = _State()
    _refresh_state(state, config, directory, names)
    assert state.snapshot is not None
    unknown = unknown_stations((s.station_id for s in state.snapshot.stations), names)
    if unknown:
        logger.warning(
            "%d station(s) absente(s) de la liste locale : exécutez 'velo refresh'",
            len(unknown),
        )

    try:
        # Pour ne pas avoir les logs dans le terminal
        with console_logging_paused(), Live(
            console=display.console, screen=True, auto_refresh=False
        ) as live:
            while True:
                body = _build_body(state, config, names)
                for remaining in range(refresh, 0, -1):
                    live.update(Group(_header(state, config, remaining), body), refresh=True)
                    sleep(1)
                live.update(Group(_header(state, config, 0, refreshing=True), body), refresh=True)
                _refresh_state(state, config, directory, names)
    except KeyboardInterrupt:
        display.say("Tableau de bord fermé.")