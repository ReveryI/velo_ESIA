"""Commande velo alerts : stations hors service, vides ou pleines."""

from __future__ import annotations

import argparse
import logging

from velo_esia import display
from velo_esia.analytics import compute_alerts, unknown_stations
from velo_esia.config import load_config, pick
from velo_esia.errors import VeloError
from velo_esia.gbfs import fetch_snapshot
from velo_esia.storage import load_station_names, network_dir

logger = logging.getLogger(__name__)


def _threshold(option: str, value: int) -> int:
    """Vérifie qu'un seuil donné en option est un entier positif ou nul."""
    if value < 0:
        raise VeloError(f"{option} doit être un entier positif ou nul (reçu : {value})")
    return value


def run(args: argparse.Namespace) -> None:
    """Affiche les alertes du réseau, classées par type.

    Priorité des seuils : option de la commande, sinon config.yaml, sinon défaut.
    """
    config = load_config()
    low_bikes = _threshold("--low-bikes", pick(args.low_bikes, config.low_bikes))
    low_docks = _threshold("--low-docks", pick(args.low_docks, config.low_docks))

    names = load_station_names(network_dir(config.folder, config.network_name))
    snapshot = fetch_snapshot(config.gbfs_url, names)

    unknown = unknown_stations((s.station_id for s in snapshot.stations), names)
    if unknown:
        logger.warning(
            "%d station(s) absente(s) de la liste locale : exécutez 'velo refresh'",
            len(unknown),
        )

    alerts = compute_alerts(snapshot.stations, low_bikes, low_docks)
    display.show(display.render_alerts(config.network_name, snapshot.last_updated, alerts, names))