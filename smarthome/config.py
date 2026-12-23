"""Pomocné funkce pro čtení konfigurace."""

from typing import Any


def parse_bool(value: Any) -> bool:
    """Převede hodnotu z prostředí nebo JSON na bool: true, 1, yes a on platí jako pravda."""
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes", "on")
