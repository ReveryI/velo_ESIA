"""Commande velo refresh."""

from datetime import datetime

from velo_esia.config import load_config
from velo_esia.gbfs import count_stations, download_static_feeds
from velo_esia.storage import network_dir, save_static_feeds


def run(args) -> None:
    """Retélécharge system_information, station_information et vehicle_types."""
    config = load_config()
    feeds = download_static_feeds(config.gbfs_url)
    save_static_feeds(network_dir(config.folder, config.network_name), feeds)

    print(f"Données mises à jour le {datetime.now():%d/%m/%Y à %H:%M}")
    print(f"{count_stations(feeds)} stations")