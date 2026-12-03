
class VeloError(Exception):
    """Erreur générique de l'outil, affichée proprement à l'utilisateur."""

class ConfigError(VeloError):
    """Le fichier config.yaml est absent ou contient une valeur invalide."""

class NetworkError(VeloError):
    """Le réseau GBFS est injoignable ou renvoie une réponse inattendue."""

class DataError(VeloError):
    """Des données (GBFS, CSV, favoris) sont absentes ou invalides."""

