"""
SmartHome Core Shared Library
=============================
Sdílené moduly pro MQTT, LoxBerry auto-config a Healthcheck.
"""

from .loxberry import get_loxberry_paths, load_loxberry_mqtt_config
from .mqtt import SmartHomeMQTTClient
from .health import HealthServer, update_status_file

__version__ = "1.0.0"
__all__ = [
    "get_loxberry_paths",
    "load_loxberry_mqtt_config",
    "SmartHomeMQTTClient",
    "HealthServer",
    "update_status_file",
]
