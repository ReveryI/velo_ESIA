"""Chemins et écriture des fichiers de données."""

import json
import re
from pathlib import Path

from velo_esia.errors import DataError


def network_dir(data_folder: Path, network_name: str) -> Path:
    """Dossier du réseau : « V'Lille » -> <data_folder>/vlille."""
    slug = re.sub(r"[^a-z0-9]+", "", network_name.lower()) or "reseau"
    return data_folder / slug


def save_static_feeds(directory: Path, feeds: dict[str, dict]) -> None:
    """Écrit les trois JSON (écriture atomique) et crée le dossier history/."""
    try:
        (directory / "history").mkdir(parents=True, exist_ok=True)
        for name, content in feeds.items():
            target = directory / f"{name}.json"
            temporary = target.with_suffix(".json.tmp")
            with temporary.open("w", encoding="utf-8") as file:
                json.dump(content, file, ensure_ascii=False)
            temporary.replace(target)  # un Ctrl+C ne laisse jamais un fichier corrompu
    except OSError as exc:
        raise DataError(f"Impossible d'écrire dans {directory} : {exc}") from exc