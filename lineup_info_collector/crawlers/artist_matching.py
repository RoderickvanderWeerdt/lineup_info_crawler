import html
import re

from unidecode import unidecode


def normalize_name(name: str) -> str:
    """Normalize an artist name for exact provider matching."""
    normalized = html.unescape(unidecode(name)).casefold()
    for suffix in ("(followed", "(be one of"):
        normalized = normalized.split(suffix, maxsplit=1)[0]
    return re.sub(r"\s+", " ", normalized).strip()


def compare_names(lineup_name: str, provider_name: str) -> bool:
    """Compare two artist names using exact normalized equality."""
    return normalize_name(lineup_name) == normalize_name(provider_name)
