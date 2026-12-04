"""Commande velo init."""

from velo_esia.config import config_path, load_config, write_default_config
from velo_esia.errors import DataError, NetworkError
from velo_esia.gbfs import count_stations, download_static_feeds
from velo_esia.storage import network_dir, save_static_feeds


def run(args) -> None:
    """Crée la configuration et le dossier de données, puis teste la connexion."""
    path = config_path()
    created = args.force or not path.exists()
    if created:
        write_default_config(path)

    config = load_config(path)  # ConfigError (message clair) si le fichier est invalide
    config.folder.mkdir(parents=True, exist_ok=True)

    print(f"Configuration {'créée' if created else 'conservée'} : {path}")
    print(f"Dossier de données créé : {config.folder}")

    try:
        feeds = download_static_feeds(config.gbfs_url)
        save_static_feeds(network_dir(config.folder, config.network_name), feeds)
    except (NetworkError, DataError) as exc:
        # La config et les dossiers existent déjà : simple avertissement
        print(f"Avertissement : connexion à {config.network_name} impossible ({exc})")
        return

    print(f"Connexion à {config.network_name} : OK ({count_stations(feeds)} stations)")