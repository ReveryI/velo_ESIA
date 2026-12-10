"""Commande velo history et lecture de l'historique."""

import argparse
import csv
import logging
from datetime import date, datetime
from pathlib import Path

from velo_esia.config import load_config
from velo_esia.errors import DataError
from velo_esia.logging_utils import setup_logging
from velo_esia.storage import network_dir

from .status_cmd import Snapshot, StationStatus

logger = logging.getLogger(__name__)


def read_bool(value: str) -> bool:
    """Convertit un booléen lu dans le CSV."""
    if value.lower() in ("true", "1"):
        return True
    if value.lower() in ("false", "0"):
        return False
    raise ValueError("booléen invalide")


def read_date(value: str) -> datetime:
    """Lit une date ISO avec son décalage horaire."""
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("décalage horaire absent")
    return result


def load_history(directory: Path) -> list[Snapshot]:
    """Regroupe les lignes CSV par date de relevé, puis les trie."""
    snapshots = {}
    try:
        for path in sorted((directory / "history").glob("*.csv")):
            with path.open(encoding="utf-8", newline="") as file:
                reader = csv.DictReader(file)
                for row in reader:
                    try:
                        timestamp = read_date(row["timestamp"])
                        status = StationStatus(
                            timestamp,
                            row["station_id"],
                            int(row["bikes"]),
                            int(row["docks"]),
                            read_bool(row["is_installed"]),
                            read_bool(row["is_renting"]),
                            read_bool(row["is_returning"]),
                            read_date(row["last_reported"]),
                        )
                        if (
                            not status.station_id
                            or status.bikes < 0
                            or status.docks < 0
                        ):
                            raise ValueError("identifiant ou quantité invalide")
                    except (KeyError, ValueError, TypeError, AttributeError) as exc:
                        logger.warning(
                            "Ligne %s ignorée dans %s : %s",
                            reader.line_num,
                            path.name,
                            exc,
                        )
                        continue
                    if timestamp not in snapshots:
                        snapshots[timestamp] = {}
                    snapshots[timestamp][status.station_id] = status
    except (OSError, csv.Error, UnicodeError) as exc:
        raise DataError(f"Impossible de lire l'historique : {exc}") from exc

    return [Snapshot(t, list(snapshots[t].values())) for t in sorted(snapshots)]


def get_periods(snapshots: list[Snapshot], interval: int) -> list[list[Snapshot]]:
    """Sépare les relevés quand l'écart atteint trois intervalles de collecte."""
    periods = []
    for snapshot in snapshots:
        if not periods:
            periods.append([snapshot])
        else:
            previous = periods[-1][-1]
            gap = (snapshot.timestamp - previous.timestamp).total_seconds()
            if gap >= 3 * interval:
                periods.append([snapshot])
            else:
                periods[-1].append(snapshot)
    return periods


def display_periods(
    periods: list[list[Snapshot]], network: str, numbers: list[int] | None = None
) -> None:
    """Affiche les périodes et le nombre de relevés."""
    if not periods:
        print("Aucun historique pour cette sélection. Lancez velo collect.")
        return
    if numbers is None:
        numbers = list(range(1, len(periods) + 1))
    total = sum(len(period) for period in periods)
    print(f"Historique {network} : {len(periods)} périodes, {total} relevés")
    print(f"{'#':<5}{'Début':<21}{'Fin':<21}{'Durée':<13}Relevés")
    for number, period in zip(numbers, periods):
        start = period[0].timestamp
        end = period[-1].timestamp
        minutes = int((end - start).total_seconds() // 60)
        duration = f"{minutes // 60} h {minutes % 60:02d}"
        print(
            f"{number:<5}{start:%d/%m/%Y %H:%M}     "
            f"{end:%d/%m/%Y %H:%M}     {duration:<13}{len(period)}"
        )


def run(args: argparse.Namespace) -> None:
    """Affiche les périodes de l'historique dans les dates demandées."""
    config = load_config()
    setup_logging(config.log_level, config.folder / "velo.log")
    try:
        start = date.fromisoformat(args.date_debut) if args.date_debut else None
        end = date.fromisoformat(args.date_fin) if args.date_fin else None
    except ValueError as exc:
        raise DataError("Date invalide : utilisez AAAA-MM-JJ") from exc
    if start and end and start > end:
        raise DataError("La date de début doit précéder la date de fin")

    directory = network_dir(config.folder, config.network_name)
    periods = get_periods(load_history(directory), config.collect_interval)
    selected = []
    numbers = []
    for number, period in enumerate(periods, 1):
        matching = []
        for snapshot in period:
            day = snapshot.timestamp.date()
            if (start is None or day >= start) and (end is None or day <= end):
                matching.append(snapshot)
        if matching:
            selected.append(matching)
            numbers.append(number)
    display_periods(selected, config.network_name, numbers)
