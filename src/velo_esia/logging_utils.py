""" Configuration du module logging (console + fichier log) """
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s : %(message)s"
FRENCH_LEVELS = {
    "DEBUG": "Débogage",
    "INFO": "Info",
    "WARNING": "Avertissement",
    "ERROR": "Erreur",
    "CRITICAL": "Erreur critique",
}
class FrenchFormatter(logging.Formatter):
    """Affiche le niveau en français dans la console : « Avertissement : ... »."""

def format(self, record: logging.LogRecord) -> str:
    level = FRENCH_LEVELS.get(record.levelname, record.levelname)
    return f"{level} : {record.getMessage()}"
    
def setup_logging(level: str = "INFO", log_file: Path | None = None) -> None:
    """Configure le module logging.
    - console (stderr) : messages du niveau choisi dans la configuration ;
    - fichier : tous les messages à partir de DEBUG, pour pouvoir enquêter.
 """
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers.clear() # évite les doublons si on appelle la fonction deux fois
    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(FrenchFormatter())
    root.addHandler(console)
    
    if log_file is not None:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(log_file, encoding="utf-8")
        except OSError as exc:
            root.warning("Impossible d'écrire le journal %s : %s", log_file, exc)
        else:
            handler.setLevel(logging.DEBUG)
            handler.setFormatter(logging.Formatter(LOG_FORMAT))
            root.addHandler(handler)
# Les bibliothèques HTTP parlent trop en Debug, on ne veut pas voir ça dans la console. Le fichier log contiendra tout. (~/.local/share/velo/velo.log)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

@contextmanager
def console_logging_paused() -> Iterator[None]:
"""Suspend l'affichage des logs dans la console (le fichier continue).
    Utile pendant le tableau de bord : un message écrit dans le terminal
    abîmerait l'écran dessiné par Rich.
"""
    root = logging.getLogger()
    consoles = [h for h in root.handlers if type(h) is logging.StreamHandler]
    old_levels = [h.level for h in consoles]
    for h in consoles:
        h.setLevel(logging.CRITICAL + 1)
    try:
        yield
    finally:
        for h, level in zip(consoles, old_levels, strict=True):
            h.setLevel(level)