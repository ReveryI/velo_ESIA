import json
from pathlib import Path


def dossier_reseau(config) -> Path:
    """Dossier du réseau (créé si besoin)."""
    dossier = Path(config.data.folder).expanduser() / "vlille"
    (dossier / "history").mkdir(parents=True, exist_ok=True)
    return dossier


def sauver_fichiers_rares(config, fichiers: dict) -> None:
    """Écrit les 3 JSON dans le dossier du réseau."""
    dossier = dossier_reseau(config)
    for nom, contenu in fichiers.items():
        cible = dossier / f"{nom}.json"
        temporaire = cible.with_suffix(".json.tmp")
        with open(temporaire, "w", encoding="utf-8") as f:
            json.dump(contenu, f, ensure_ascii=False)
        temporaire.replace(cible)