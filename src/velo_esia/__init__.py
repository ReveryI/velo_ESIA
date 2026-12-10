from . import history_cmd, init_cmd, query_cmd, refresh_cmd, station_cmd, status_cmd

__all__ = [
    "history_cmd",
    "init_cmd",
    "query_cmd",
    "refresh_cmd",
    "station_cmd",
    "status_cmd",
]

__version__ = "0.1.0"


def main() -> int:
    from velo_esia.cli import main as cli_main

    return cli_main()
