"""Commande velo query."""

import argparse
import logging
from datetime import date, datetime, time

from velo_esia.config import load_config
from velo_esia.errors import DataError
from velo_esia.logging_utils import setup_logging
from velo_esia.storage import network_dir

from .history_cmd import display_periods, get_periods, load_history
from .station_cmd import load_stations
from .status_cmd import Snapshot, StationStatus, in_service

logger = logging.getLogger(__name__)
DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
ENGLISH_DAYS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


def parse_days(values: list[str] | None) -> set[int]:
    """Convertit les jours demandés en numéros (lundi = 0)."""
    if not values:
        return set(range(7))
    days = set()
    for value in values:
        for word in value.lower().split(","):
            word = word.strip()
            if word == "weekdays":
                days.update(range(5))
            elif word == "weekend":
                days.update((5, 6))
            elif word in DAYS:
                days.add(DAYS.index(word))
            elif word in ENGLISH_DAYS:
                days.add(ENGLISH_DAYS.index(word))
            elif word in [str(i) for i in range(1, 8)]:
                days.add(int(word) - 1)
            else:
                raise DataError(f"Jour inconnu : {word}")
    return days


def parse_hours(value: str | None) -> tuple[int, int]:
    """Lit une plage horaire, borne de fin exclue."""
    if value is None:
        return 0, 24
    try:
        start, end = [int(hour) for hour in value.split("-")]
        if not 0 <= start < end <= 24:
            raise ValueError
    except ValueError as exc:
        raise DataError("Plage horaire invalide : utilisez par exemple 7-9") from exc
    return start, end


def parse_bound(value: str | None, end: bool = False) -> datetime | None:
    """Lit une date ou une date avec heure, dans l'heure locale du relevé."""
    if value is None:
        return None
    try:
        if len(value) == 10:
            return datetime.combine(
                date.fromisoformat(value), time.max if end else time.min
            )
        result = datetime.fromisoformat(value)
        if result.tzinfo is not None:
            raise ValueError
        return result
    except ValueError as exc:
        raise DataError("Date invalide : utilisez AAAA-MM-JJ [HH:MM]") from exc


def select_data(
    periods: list[list[Snapshot]], args: argparse.Namespace
) -> tuple[list[StationStatus], list[int]]:
    """Sélectionne les lignes correspondant aux périodes, dates, jours et heures."""
    start = parse_bound(args.date_debut)
    end = parse_bound(args.date_fin, end=True)
    if args.date:
        try:
            day = date.fromisoformat(args.date)
        except ValueError as exc:
            raise DataError("Date invalide : utilisez AAAA-MM-JJ") from exc
    else:
        day = None
    if start and end and start > end:
        raise DataError("La date de début doit précéder la date de fin")
    days = parse_days(args.days)
    first_hour, last_hour = parse_hours(args.hours)
    if args.period and any(n < 1 or n > len(periods) for n in args.period):
        raise DataError("Numéro de période inconnu")

    rows = []
    numbers = []
    for number, period in enumerate(periods, 1):
        if args.period and number not in args.period:
            continue
        for snapshot in period:
            moment = snapshot.timestamp.replace(tzinfo=None)
            if (start and moment < start) or (end and moment > end):
                continue
            if day and moment.date() != day:
                continue
            if (
                moment.weekday() not in days
                or not first_hour <= moment.hour < last_hour
            ):
                continue
            for station in snapshot.statuses:
                if (
                    args.station is None or station.station_id == args.station
                ) and in_service(station):
                    rows.append(station)
                    if number not in numbers:
                        numbers.append(number)
    return rows, numbers


def calculate_metrics(rows: list[StationStatus]) -> dict[str, float]:
    """Calcule les moyennes et les taux à partir des lignes disponibles."""
    count = len(rows)
    return {
        "avg_bikes": sum(row.bikes for row in rows) / count,
        "avg_docks": sum(row.docks for row in rows) / count,
        "empty_rate": 100 * sum(row.bikes == 0 for row in rows) / count,
        "full_rate": 100 * sum(row.docks == 0 for row in rows) / count,
    }


def group_data(rows: list[StationStatus], by: str | None) -> dict:
    """Regroupe les lignes selon le critère choisi."""
    groups = {}
    for row in rows:
        if by == "station":
            key = row.station_id
        elif by == "hour":
            key = row.timestamp.hour
        elif by == "weekday":
            key = row.timestamp.weekday()
        elif by == "day":
            key = row.timestamp.date()
        else:
            key = "Total"
        if key not in groups:
            groups[key] = []
        groups[key].append(row)
    return groups


def display_results(
    rows: list[StationStatus], args: argparse.Namespace, names: dict[str, str]
) -> None:
    """Affiche les métriques par groupe et applique le classement demandé."""
    groups = group_data(rows, args.by)
    results = []
    for key, group in groups.items():
        count = len({row.timestamp for row in group})
        results.append((key, calculate_metrics(group), count))
    if args.top is not None:
        results.sort(key=lambda result: result[1][args.metric[0]], reverse=True)
        results = results[: args.top]
    else:
        results.sort(key=lambda result: result[0])

    print(
        f"{'Groupe':<32}"
        + "".join(f"{metric:>15}" for metric in args.metric)
        + f"{'Relevés':>10}"
    )
    for key, metrics, count in results:
        if args.by == "station":
            label = f"{key} {names.get(key, '')}".strip()
        elif args.by == "weekday":
            label = DAYS[key]
        elif args.by == "hour":
            label = f"{key:02d} h"
        else:
            label = str(key)
        line = f"{label:<32}"
        for metric in args.metric:
            value = f"{metrics[metric]:.1f}"
            if metric.endswith("_rate"):
                value += " %"
            line += f"{value:>15}"
        print(line + f"{count:>10}")


def run(args: argparse.Namespace) -> None:
    """Analyse les relevés sélectionnés et affiche les résultats."""
    config = load_config()
    setup_logging(config.log_level, config.folder / "velo.log")
    directory = network_dir(config.folder, config.network_name)
    periods = get_periods(load_history(directory), config.collect_interval)
    if args.top is not None and args.top < 1:
        raise DataError("--top doit être supérieur à zéro")
    try:
        rows, numbers = select_data(periods, args)
    except DataError:
        display_periods(periods, config.network_name)
        raise
    if not rows:
        display_periods(periods, config.network_name)
        raise DataError("Aucune donnée exploitable pour cette sélection")

    count = len({row.timestamp for row in rows})
    print(f"Données : périodes {', '.join(map(str, numbers))} - {count} relevés")
    if len(numbers) > 1:
        logger.warning("La sélection comporte des interruptions.")
    names = {}
    if args.by == "station":
        try:
            names = {
                station["station_id"]: station["name"]
                for station in load_stations(directory)
            }
        except DataError:
            logger.warning(
                "Noms de stations indisponibles : affichage des identifiants seuls."
            )
    display_results(rows, args, names)
