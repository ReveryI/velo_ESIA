"""Commande velo favorites : afficher, ajouter et retirer des stations favorites."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from velo_esia import display
from velo_esia.analytics import favorite_rows, unknown_stations
from velo_esia.config import Config, load_config
from velo_esia.errors import DataError, VeloError
from velo_esia.gbfs import fetch_snapshot
from velo_esia.storage import (
    load_favorites,
    load_station_names,
    network_dir,
    save_favorites,
)

logger = logging.getLogger(__name__)

MAX_FAVORITES = 10  # fixé par l'enonce


def _require_id(action: str, station_id: str | None) -> str:
    """Vérifie qu'un identifiant a été donné pour add / remove."""
    if station_id is None or not station_id.strip():
        raise VeloError(
            f"Indiquez l'identifiant de la station : velo favorites {action} <id> "
            "(voir 'velo station search <texte>')"
        )
    return station_id.strip()


def add_favorite(directory: Path, station_id: str) -> None:
    """Ajoute une station aux favoris (erreur si inconnue, déjà favorite ou liste pleine)."""
    names = load_station_names(directory)
    if station_id not in names:
        raise VeloError(
            f"Station inconnue : {station_id} "
            "(cherchez-la avec 'velo station search <texte>')"
        )
    favorites = load_favorites(directory)
    if station_id in favorites:
        raise VeloError(f"La station {station_id} ({names[station_id]}) est déjà dans les favoris")
    if len(favorites) >= MAX_FAVORITES:
        raise VeloError(
            f"Liste de favoris pleine ({MAX_FAVORITES} maximum) : "
            "retirez-en un avec 'velo favorites remove <id>'"
        )
    favorites.append(station_id)
    save_favorites(directory, favorites)
    logger.info("Favori ajouté : %s", station_id)
    display.say(
        f"Station {station_id} ({names[station_id]}) ajoutée aux favoris "
        f"({len(favorites)}/{MAX_FAVORITES})"
    )


def remove_favorite(directory: Path, station_id: str) -> None:
    """Retire une station des favoris (erreur si elle n'y est pas)."""
    favorites = load_favorites(directory)
    if station_id not in favorites:
        raise VeloError(f"La station {station_id} n'est pas dans les favoris")
    favorites.remove(station_id)
    save_favorites(directory, favorites)
    logger.info("Favori retiré : %s", station_id)
    try:
        name = load_station_names(directory).get(station_id)
    except DataError: 
        name = None
    detail = f" ({name})" if name else ""
    display.say(f"Station {station_id}{detail} retirée des favoris ({len(favorites)}/{MAX_FAVORITES})")


def show_favorites(config: Config, directory: Path) -> None:
    """Affiche l'état en temps réel des stations favorites."""
    favorites = load_favorites(directory)
    if not favorites:
        display.say("Aucun favori pour le moment.")
        display.say("Cherchez une station : velo station search <texte>")
        display.say("Puis ajoutez-la     : velo favorites add <id>")
        return

    names = load_station_names(directory)
    snapshot = fetch_snapshot(config.gbfs_url, names)
    unknown = unknown_stations(favorites, names)
    if unknown:
        logger.warning(
            "Favori(s) absent(s) de la liste locale (%s) : exécutez 'velo refresh'",
            ", ".join(unknown),
        )
    rows = favorite_rows(favorites, snapshot.stations, names, config.low_bikes, config.low_docks)
    display.show(display.render_favorites(rows))


def run(args: argparse.Namespace) -> None:
    """Point d'entrée : sans action affiche les favoris, sinon add / remove."""
    config = load_config()
    directory = network_dir(config.folder, config.network_name)
    if args.action is None:
        show_favorites(config, directory)
    elif args.action == "add":
        add_favorite(directory, _require_id("add", args.station_id))
    else:
        remove_favorite(directory, _require_id("remove", args.station_id))