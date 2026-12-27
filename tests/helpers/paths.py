from pathlib import Path


def contract_anchor(filename):
    """Source readers expect an entry one directory below the project root."""
    return Path(filename).resolve().parent
