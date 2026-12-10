"""Rendu terminal Rich, séparé des calculs métier."""

from collections.abc import Mapping, Sequence
from datetime import datetime

from rich.console import Console, Group, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from velo_esia.analytics import bikes_available, docks_available, station_id

console = Console()


def show(content: RenderableType) -> None:
    """Affiche un rendu Rich."""
    console.print(content)


def say(message: str) -> None:
    """Affiche un message simple."""
    console.print(message)


def format_datetime(value: datetime | None) -> str:
    """Formate une date pour les messages des commandes."""
    return value.strftime("%d/%m/%Y %H:%M:%S") if value is not None else ""


def _station_table(
    stations: Sequence[object], names: Mapping[str, str], title: str
) -> Table:
    table = Table(title=title)
    table.add_column("ID")
    table.add_column("Station")
    table.add_column("Vélos", justify="right")
    table.add_column("Places", justify="right")
    for station in stations:
        identifier = station_id(station)
        table.add_row(
            identifier,
            names.get(identifier, str(getattr(station, "name", ""))),
            str(bikes_available(station)),
            str(docks_available(station)),
        )
    return table


def render_alerts(
    network: str,
    last_updated: datetime,
    alerts: Mapping[str, Sequence[object]],
    names: Mapping[str, str],
) -> RenderableType:
    """Construit le tableau des stations en alerte."""
    alert_groups = ("inactive", "empty", "full")
    subtitle = f"Données du {format_datetime(last_updated)}"
    if not any(alerts.get(key, ()) for key in alert_groups):
        return Panel(Text("Aucune alerte."), title=f"Alertes {network}", subtitle=subtitle)

    sections = [
        _station_table(alerts.get("inactive", ()), names, "Hors service"),
        _station_table(alerts.get("empty", ()), names, "Presque vides"),
        _station_table(alerts.get("full", ()), names, "Presque pleines"),
    ]
    return Panel(
        Group(*sections),
        title=f"Alertes {network}",
        subtitle=subtitle,
    )


def _with_delta(value: object, delta: object) -> str:
    if isinstance(delta, int):
        return f"{value} ({delta:+})"
    return str(value)


def render_favorites(rows: Sequence[Mapping[str, object]]) -> RenderableType:
    """Construit le tableau des favoris."""
    table = Table(title="Stations favorites")
    for column in ("ID", "Station", "Vélos", "Places", "État"):
        table.add_column(column, justify="right" if column in ("Vélos", "Places") else "left")
    for row in rows:
        table.add_row(
            str(row["station_id"]),
            str(row["name"]),
            _with_delta(row["bikes"], row.get("delta_bikes")),
            _with_delta(row["docks"], row.get("delta_docks")),
            str(row["state"]),
        )
    return table


def render_collect_report(
    network: str,
    recorded: int,
    ignored: int,
    errors: int,
    first: datetime | None,
    last: datetime | None,
) -> RenderableType:
    """Construit le bilan de fin de collecte."""
    table = Table(title=f"Bilan de collecte - {network}")
    table.add_column("Relevés enregistrés", justify="right")
    table.add_column("Ignorés", justify="right")
    table.add_column("Erreurs", justify="right")
    table.add_column("Premier")
    table.add_column("Dernier")
    table.add_row(
        str(recorded),
        str(ignored),
        str(errors),
        format_datetime(first) or "-",
        format_datetime(last) or "-",
    )
    return table


def render_dashboard_header(
    network: str,
    last_updated: datetime,
    remaining: int,
    refreshing: bool = False,
    error: str | None = None,
) -> RenderableType:
    """Construit l'en-tête et le compte à rebours du tableau de bord."""
    state = f"Mise à jour dans {remaining}s"
    if refreshing:
        state = "Actualisation..."
    if error:
        state = f"{state} | Erreur : {error}"
    return Panel(
        Text(f"{network} | Données du {format_datetime(last_updated)} | {state}"),
        title="Tableau de bord",
    )


def render_dashboard_body(
    stats: Mapping[str, int | float],
    favorites: Sequence[Mapping[str, object]],
    alerts: Mapping[str, Sequence[object]],
    names: Mapping[str, str],
) -> RenderableType:
    """Construit les statistiques, les favoris et les alertes du tableau de bord."""
    summary = Table(title="État du réseau")
    summary.add_column("Stations")
    summary.add_column("En service", justify="right")
    summary.add_column("Hors service", justify="right")
    summary.add_column("Vélos", justify="right")
    summary.add_column("Places", justify="right")
    summary.add_column("Remplissage", justify="right")
    summary.add_row(
        str(stats["total"]),
        str(stats["active"]),
        str(stats["inactive"]),
        str(stats["bikes"]),
        str(stats["docks"]),
        f"{stats['fill_rate']:.0f} %",
    )
    sections: list[RenderableType] = [summary, render_favorites(favorites)]
    for key, title in (
        ("inactive", "Hors service"),
        ("empty", "Presque vides"),
        ("full", "Presque pleines"),
    ):
        stations = alerts.get(key, ())
        if stations:
            sections.append(_station_table(stations, names, title))
    return Group(*sections)