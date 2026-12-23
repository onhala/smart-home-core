"""Jednotné logování služeb: konzole a rotovaný soubor."""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from typing import Optional

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def setup_logging(
    name: Optional[str] = None,
    log_file: Optional[str] = None,
    level: int = logging.INFO,
    fmt: str = LOG_FORMAT,
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 2,
    file_mode: Optional[int] = None,
) -> logging.Logger:
    """Nastaví logger `name` (bez názvu kořenový) a vrátí ho.

    Opakované volání nahradí vlastní handlery, řádky se tedy nezdvojí. Když do souboru nejde
    zapisovat, služba běží dál a loguje jen na konzoli.
    """
    log = logging.getLogger(name)
    log.setLevel(level)
    for handler in [h for h in log.handlers if getattr(h, "_smarthome", False)]:
        log.removeHandler(handler)
        handler.close()

    def _add(handler: logging.Handler):
        handler.setFormatter(logging.Formatter(fmt))
        handler._smarthome = True
        log.addHandler(handler)

    _add(logging.StreamHandler(sys.stdout))
    if log_file:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
            _add(RotatingFileHandler(log_file, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"))
        except OSError as e:
            log.error(f"Nelze logovat do souboru {log_file}: {e}")
        else:
            if file_mode is not None:
                try:
                    os.chmod(log_file, file_mode)
                except OSError:
                    pass  # soubor patří jinému uživateli, zápis přesto funguje
    return log
