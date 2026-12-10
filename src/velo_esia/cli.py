"""Point d'entrée CLI (argparse) et routage des sous-commandes."""

import argparse
import sys
from pathlib import Path

from .commands import (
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
from .config import ConfigError, DEFAULTS, load_config
from .errors import VeloError
from .logging_utils import setup_logging

METRIQUES = ["avg_bikes", "avg_docks", "empty_rate", "full_rate"]
GROUPES = ["station", "hour", "weekday", "day"]


def main(argv: list[str] | None = None) -> int:
    """Analyse les arguments, lance la commande et renvoie le code de sortie."""
    parser = argparse.ArgumentParser(
        prog="velo",
        description="Vélo : données ouvertes des vélos en libre-service (V'Lille)",
    )
    sub = parser.add_subparsers(dest="commande", required=True, metavar="COMMANDE")

    # velo init [--force]
    p = sub.add_parser("init", help="Prépare l'outil (config, dossiers, téléchargements)")
    p.add_argument("--force", action="store_true", help="Écrase la configuration existante")
    p.set_defaults(func=init_cmd.run)

    # velo refresh
    p = sub.add_parser("refresh", help="Met à jour les données qui changent rarement")
    p.set_defaults(func=refresh_cmd.run)

    # velo status
    p = sub.add_parser("status", help="Résumé de l'état du réseau en temps réel")
    p.set_defaults(func=status_cmd.run)  # -> status_cmd.run

    # velo station search <texte> | velo station list
    p = sub.add_parser("station", help="Chercher ou lister les stations")
    p.set_defaults(func=station_cmd.run)  # -> station_cmd.run
    station_sub = p.add_subparsers(dest="action", required=True)
    p_search = station_sub.add_parser("search", help="Chercher une station par son nom")
    p_search.add_argument("texte", help="Texte à chercher dans le nom")
    station_sub.add_parser("list", help="Lister toutes les stations")

    # velo favorites [add <id> | remove <id>]
    p = sub.add_parser("favorites", help="Afficher, ajouter ou retirer des favoris")
    p.add_argument("action", nargs="?", choices=["add", "remove"])
    p.add_argument("station_id", nargs="?", help="Identifiant de la station")
    p.set_defaults(func=favorites_cmd.run)

    # velo alerts [--low-bikes N] [--low-docks N]
    p = sub.add_parser("alerts", help="Stations vides, pleines ou hors service")
    p.add_argument("--low-bikes", type=int, default=None, help="Seuil de vélos (presque vide)")
    p.add_argument("--low-docks", type=int, default=None, help="Seuil de places (presque pleine)")
    p.set_defaults(func=alerts_cmd.run)

    # velo dashboard [--refresh SECONDES]
    p = sub.add_parser("dashboard", help="Tableau de bord en temps réel")
    p.add_argument("--refresh", type=int, default=None, help="Secondes entre deux mises à jour")
    p.set_defaults(func=dashboard_cmd.run)

    # velo collect [--interval S] [--duration D | --until "AAAA-MM-JJ HH:MM" | --once]
    p = sub.add_parser("collect", help="Enregistre l'état des stations à intervalle régulier")
    p.add_argument("--interval", type=int, default=None, help="Secondes entre deux relevés")
    fin = p.add_mutually_exclusive_group()
    fin.add_argument("--duration", help="Arrêt après une durée (ex : 3h)")
    fin.add_argument("--until", help='Arrêt à une date (ex : "2026-11-20 22:00")')
    fin.add_argument("--once", action="store_true", help="Un seul relevé")
    p.set_defaults(func=collect_cmd.run)

    # velo history [--from AAAA-MM-JJ] [--to AAAA-MM-JJ]
    p = sub.add_parser("history", help="Périodes et relevés enregistrés")
    p.add_argument("--from", dest="date_debut", help="Date de début (AAAA-MM-JJ)")
    p.add_argument("--to", dest="date_fin", help="Date de fin (AAAA-MM-JJ)")
    p.set_defaults(func=history_cmd.run)  # -> history_cmd.run

    # velo query --metric M [M ...] [sélection] [--by G] [--top N]
    p = sub.add_parser("query", help="Analyse l'historique enregistré")
    p.add_argument("--metric", nargs="+", required=True, choices=METRIQUES)
    p.add_argument("--date", help="Un jour (AAAA-MM-JJ)")
    p.add_argument("--from", dest="date_debut", help="Début (AAAA-MM-JJ [HH:MM])")
    p.add_argument("--to", dest="date_fin", help="Fin (AAAA-MM-JJ [HH:MM])")
    p.add_argument("--period", nargs="+", type=int, help="Numéros de périodes (velo history)")
    p.add_argument("--days", nargs="+", help="weekdays, weekend ou une liste de jours")
    p.add_argument("--hours", help="Plage horaire (ex : 7-9)")
    p.add_argument("--station", help="Identifiant d'une station")
    p.add_argument("--by", choices=GROUPES, help="Regrouper les résultats")
    p.add_argument("--top", type=int, help="Garder les N premiers résultats")
    p.set_defaults(func=query_cmd.run)  # -> query_cmd.run

    args = parser.parse_args(argv)

    try:
        config = load_config()
        log_level = config.log_level
        log_file = config.folder / "velo.log"
    except ConfigError:
        log_level = DEFAULTS["logging"]["level"]
        log_file = Path(DEFAULTS["data"]["folder"]) / "velo.log"
    setup_logging(log_level, log_file)

    try:
        args.func(args)
    except VeloError as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())