"""Commande velo collect : enregistre l'état du réseau à intervalle régulier.

Un fichier CSV par jour (AAAA-MM-JJ.csv), nommé d'après la date de chaque
relevé : une collecte qui passe minuit continue dans le fichier du lendemain.
"""

from __future__ import annotations

import argparse
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from time import monotonic, sleep

from velo_esia import display
from velo_esia.config import MIN_INTERVAL, Config, load_config, pick
from velo_esia.errors import DataError, NetworkError, VeloError
from velo_esia.gbfs import fetch_snapshot
from velo_esia.storage import (
    append_snapshot,
    history_dir,
    last_recorded_timestamp,
    load_station_names,
    network_dir,
)

logger = logging.getLogger(__name__)

_DURATION_PART = re.compile(r"(\d+)\s*(d|h|min|m|s)")
_DURATION_FULL = re.compile(r"(?:\d+\s*(?:d|h|min|m|s)\s*)+")
_UNIT_SECONDS = {"d": 86400, "h": 3600, "min": 60, "m": 60, "s": 1}


@dataclass
class _Report:
    """Compteurs du bilan affiché en fin de collecte."""

    recorded: int = 0
    ignored: int = 0
    errors: int = 0
    first: datetime | None = None
    last: datetime | None = None


def _now() -> datetime:
    """Date et heure locales avec décalage horaire."""
    return datetime.now().astimezone()


def parse_duration(text: str) -> timedelta:
    """Convertit « 3h », « 90m », « 1h30m » ou « 45s » en durée (d, h, m/min, s)."""
    cleaned = text.strip().lower()
    if not _DURATION_FULL.fullmatch(cleaned):
        raise VeloError(f"Durée invalide : « {text} » (exemples : 90m, 3h, 1h30m)")
    seconds = sum(int(n) * _UNIT_SECONDS[unit] for n, unit in _DURATION_PART.findall(cleaned))
    if seconds <= 0:
        raise VeloError("La durée de --duration doit être supérieure à zéro")
    try:
        return timedelta(seconds=seconds)
    except OverflowError:
        raise VeloError(f"Durée trop grande : « {text} »") from None


def parse_until(text: str, now: datetime) -> datetime:
    """Convertit « AAAA-MM-JJ HH:MM » (heure locale) en date ; doit être dans le futur."""
    try:
        moment = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        raise VeloError(
            f"Date invalide pour --until : « {text} » (format attendu : \"AAAA-MM-JJ HH:MM\")"
        ) from None
    moment = moment.astimezone()  
    if moment <= now:
        raise VeloError(f"--until doit être dans le futur (reçu : {text})")
    return moment


def _stop_time(args, now: datetime) -> datetime | None:
    """Date d'arrêt automatique demandée (None : jusqu'à Ctrl+C ou un seul relevé)."""
    if args.duration:
        return now + parse_duration(args.duration)
    if args.until:
        return parse_until(args.until, now)
    return None


def _collect_once(
    config: Config,
    history: Path,
    last_seen: datetime | None,
    report: _Report,
    once: bool,
    names: dict[str, str],
) -> datetime | None:
    """Télécharge et enregistre un relevé ; renvoie la date du dernier relevé enregistré."""
    try:
        snapshot = fetch_snapshot(config.gbfs_url, names)
    except (NetworkError, DataError) as exc:
        report.errors += 1
        if once:
            raise
        # Erreur réseau : journalisée, la collecte réessaie au prochain intervalle.
        logger.warning("Relevé impossible, nouvel essai au prochain intervalle : %s", exc)
        return last_seen

    # Données déjà enregistrée/pas de doublon.
    if last_seen is not None and snapshot.last_updated <= last_seen:
        report.ignored += 1
        logger.info("Relevé ignoré : last_updated %s déjà enregistré", snapshot.last_updated)
        display.say(
            f"{_now():%H:%M:%S}  données inchangées (du {snapshot.last_updated:%H:%M:%S}) : "
            "relevé ignoré"
        )
        return last_seen

    path = append_snapshot(history, snapshot)  # DataError : disque plein... la collecte s'arrête
    report.recorded += 1
    report.first = report.first or snapshot.last_updated
    report.last = snapshot.last_updated
    logger.info(
        "Relevé enregistré : %s (%d stations) dans %s",
        snapshot.last_updated.isoformat(timespec="seconds"),
        len(snapshot.stations),
        path,
    )
    display.say(
        f"{_now():%H:%M:%S}  relevé n°{report.recorded} enregistré "
        f"({len(snapshot.stations)} stations) -> {path.name}"
    )
    return snapshot.last_updated


def _collect_loop(
    config: Config,
    history: Path,
    interval: int,
    once: bool,
    stop_at: datetime | None,
    report: _Report,
    names: dict[str, str],
) -> None:
    """Boucle de collecte : un relevé au démarrage, puis un toutes les ``interval`` secondes."""
    last_seen = last_recorded_timestamp(history)
    base_mono, base_wall, tick = monotonic(), _now(), 0
    while True:
        last_seen = _collect_once(config, history, last_seen, report, once, names)
        if once:
            return
        tick += 1
        #Cadence fixe calculée depuis le debut
        next_wall = base_wall + timedelta(seconds=tick * interval)
        if stop_at is not None and next_wall > stop_at:
            return
        delay = base_mono + tick * interval - monotonic()
        if delay <= 0:  # en retard (veille, réseau lent) --> on repart d'ici
            if stop_at is not None and _now() > stop_at:
                return
            base_mono, base_wall, tick = monotonic(), _now(), 0
            continue
        sleep(delay)


def run(args: argparse.Namespace) -> None:
    """Lance la collecte ; un bilan est affiché à la fin, même après Ctrl+C."""
    config = load_config()
    interval = pick(args.interval, config.collect_interval)
    if interval < MIN_INTERVAL:
        raise VeloError(
            f"--interval doit valoir au moins {MIN_INTERVAL} secondes (reçu : {interval})"
        )
    once = bool(args.once)
    stop_at = _stop_time(args, _now())
    directory = network_dir(config.folder, config.network_name)
    names = load_station_names(directory)
    history = history_dir(directory)

    if once:
        display.say(f"Collecte {config.network_name} : un seul relevé")
    else:
        end = f"jusqu'au {display.format_datetime(stop_at)}" if stop_at else "jusqu'à Ctrl+C"
        display.say(f"Collecte {config.network_name} : un relevé toutes les {interval} s, {end}")
    logger.info("Collecte démarrée (intervalle %d s) dans %s", interval, history)

    report = _Report()
    try:
        _collect_loop(config, history, interval, once, stop_at, report, names)
    except KeyboardInterrupt:
        display.say("\nCollecte interrompue (Ctrl+C)")
    finally:
        logger.info("Collecte terminée : %d relevé(s) enregistré(s)", report.recorded)
        display.show(
            display.render_collect_report(
                config.network_name,
                report.recorded,
                report.ignored,
                report.errors,
                report.first,
                report.last,
            )
        )