__version__ = "0.1.0"


def main() -> int:
    from velo_esia.cli import main as cli_main

    return cli_main()
