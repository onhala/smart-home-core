"""
SmartHome Core Shared Library
=============================
Sdílené moduly pro MQTT, LoxBerry auto-config, logování a Healthcheck.
"""

from .config import parse_bool
from .loxberry import get_loxberry_loglevel, get_loxberry_paths, load_loxberry_mqtt_config
from .logs import setup_logging
from .mqtt import SmartHomeMQTTClient
from .health import HealthServer, update_status_file, write_json_atomic

__version__ = "1.1.0"
__all__ = [
    "get_loxberry_loglevel",
    "get_loxberry_paths",
    "load_loxberry_mqtt_config",
    "SmartHomeMQTTClient",
    "HealthServer",
    "parse_bool",
    "setup_logging",
    "update_status_file",
    "write_json_atomic",
]
