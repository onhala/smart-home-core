"""
LoxBerry Environment & MQTT Config Loader
=========================================
Automaticky detekuje cestu $LBHOME a načítá přihlašovací údaje
z LoxBerry MQTT Gateway V2 (/opt/loxberry/config/system/mqttgateway.json / .ini).
"""

import configparser
import json
import logging
import os
import subprocess
import sys
from typing import Any, Dict, Optional


# Klíče se porovnávají bez ohledu na velikost písmen
_SPECIFIC_KEYS = {
    "brokeruser": "MQTT_USERNAME",
    "mqttuser": "MQTT_USERNAME",
    "brokerpass": "MQTT_PASSWORD",
    "mqttpass": "MQTT_PASSWORD",
    "brokeraddress": "MQTT_HOST",
    "brokerhost": "MQTT_HOST",
    "mqttserver": "MQTT_HOST",
    "brokerport": "MQTT_PORT",
    "mqttport": "MQTT_PORT",
}
_GENERIC_KEYS = {
    "user": "MQTT_USERNAME",
    "username": "MQTT_USERNAME",
    "pass": "MQTT_PASSWORD",
    "password": "MQTT_PASSWORD",
    "server": "MQTT_HOST",
    "host": "MQTT_HOST",
    "port": "MQTT_PORT",
}
_MQTT_SECTION_HINTS = ("mqtt", "broker", "cred")


def _walk(d: dict, in_mqtt: bool = False):
    """Projde konfiguraci a vrací (klíč, hodnota, zda leží v MQTT sekci)."""
    for k, v in d.items():
        key = str(k).lower()
        if isinstance(v, dict):
            yield from _walk(v, in_mqtt or any(h in key for h in _MQTT_SECTION_HINTS))
        else:
            yield key, v, in_mqtt


# Oficiální SDK LoxBerry zná údaje brokeru nezávisle na verzi a umístění konfigurace
_SDK_SCRIPT = (
    'require_once "loxberry_io.php"; '
    'if (function_exists("mqtt_connectiondetails")) { echo json_encode(mqtt_connectiondetails()); }'
)

# Úrovně logu LoxBerry: 3 = chyby, 4 = varování, 6 = informace, 7 = ladění
_LOGLEVELS = {
    0: logging.CRITICAL,
    1: logging.ERROR,
    2: logging.ERROR,
    3: logging.ERROR,
    4: logging.WARNING,
    5: logging.INFO,
    6: logging.INFO,
    7: logging.DEBUG,
}


def _plugin_dir(value: Optional[str], default: str, plugin: str) -> str:
    """Složka pluginu; proměnná prostředí smí ukazovat na ni i na nadřazenou složku."""
    path = (value or default).rstrip("/")
    return path if os.path.basename(path) == plugin else os.path.join(path, plugin)


def get_loxberry_paths(plugin: Optional[str] = None) -> Dict[str, str]:
    """Detekuje prostředí LoxBerry a vrací systémové cesty.

    S názvem pluginu míří LBPDATA, LBPLOG a LBPCONFIG do jeho vlastních složek.
    """
    paths = {}
    lb_home = (
        os.environ.get("LBHOMEDIR")
        or os.environ.get("LBHOME")
        or ("/opt/loxberry" if os.path.exists("/opt/loxberry") else None)
    )
    if lb_home and os.path.exists(lb_home):
        paths["LBHOME"] = lb_home
        paths["LBPDATA"] = os.environ.get("LBPDATA", os.path.join(lb_home, "data", "plugins"))
        paths["LBPLOG"] = os.environ.get("LBPLOG", os.path.join(lb_home, "log", "plugins"))
        paths["LBPCONFIG"] = os.environ.get("LBPCONFIG", os.path.join(lb_home, "config", "plugins"))
        paths["LBPMQTT_JSON"] = os.path.join(lb_home, "config", "system", "mqttgateway.json")
        paths["LBPMQTT_INI"] = os.path.join(lb_home, "config", "system", "mqttgateway.ini")
        if plugin:
            for name in ("LBPDATA", "LBPLOG", "LBPCONFIG"):
                paths[name] = _plugin_dir(os.environ.get(name), paths[name], plugin)
    return paths


def _sdk_connection_details() -> Dict[str, Any]:
    """Údaje brokeru z PHP SDK LoxBerry; prázdné, když SDK není k dispozici."""
    try:
        result = subprocess.run(["php", "-r", _SDK_SCRIPT], capture_output=True, text=True, timeout=4)
        data = json.loads(result.stdout) if result.returncode == 0 and result.stdout.strip() else {}
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def get_loxberry_loglevel(plugin: str, paths: Optional[Dict[str, str]] = None) -> Optional[int]:
    """Úroveň logu nastavená v LoxBerry pro plugin jako konstanta `logging`, jinak None."""
    lb_home = (get_loxberry_paths() if paths is None else paths).get("LBHOME")
    if not lb_home:
        return None
    for folder in ("data", "config"):
        try:
            with open(os.path.join(lb_home, folder, "system", "plugindatabase.json"), encoding="utf-8") as f:
                plugins = json.load(f)["plugins"].values()
            for entry in plugins:
                if isinstance(entry, dict) and entry.get("name") == plugin:
                    level = _LOGLEVELS.get(int(entry["loglevel"]))
                    if level is not None:
                        return level
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def load_loxberry_mqtt_config(paths: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Načte přihlašovací údaje k LoxBerry Mosquitto brokeru.

    Pořadí: PHP SDK LoxBerry, mqttgateway.json, mqttgateway.ini. Pozdější zdroj jen doplní,
    co předchozí neznal.
    """
    if paths is None:
        paths = get_loxberry_paths()

    mqtt_cfg = {}
    mqtt_json = paths.get("LBPMQTT_JSON")
    mqtt_ini = paths.get("LBPMQTT_INI")

    def _extract_from_dict(d: dict):
        entries = list(_walk(d))
        address_port = []
        # Má-li soubor MQTT sekci nebo MQTT klíče, obecné klíče cizích sekcí se ignorují
        has_mqtt = any(in_mqtt or key in _SPECIFIC_KEYS for key, _, in_mqtt in entries)

        # Nejdřív jednoznačné klíče (brokerport), až potom obecné (port)
        for specific in (True, False):
            for key, value, in_mqtt in entries:
                name = (_SPECIFIC_KEYS if specific else _GENERIC_KEYS).get(key)
                if not name or not value or name in mqtt_cfg:
                    continue
                if not specific and has_mqtt and not in_mqtt:
                    continue
                if name == "MQTT_PORT":
                    try:
                        mqtt_cfg[name] = int(value)
                    except ValueError:
                        pass
                elif name == "MQTT_HOST":
                    # brokeraddress bývá ve tvaru host:port
                    host, _, port = str(value).partition(":")
                    if port.isdigit():
                        mqtt_cfg[name] = host
                        address_port.append(int(port))
                    else:
                        mqtt_cfg[name] = str(value)
                else:
                    mqtt_cfg[name] = str(value)
        if address_port:
            mqtt_cfg.setdefault("MQTT_PORT", address_port[0])

    if paths.get("LBHOME"):
        _extract_from_dict({"mqtt": _sdk_connection_details()})

    # Host a účet musí být ze stejného zdroje, úplné údaje z SDK se už nedoplňují
    if mqtt_cfg.get("MQTT_HOST") and mqtt_cfg.get("MQTT_USERNAME") and mqtt_cfg.get("MQTT_PASSWORD"):
        return mqtt_cfg

    if mqtt_json and os.path.exists(mqtt_json):
        try:
            with open(mqtt_json, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    _extract_from_dict(data)
        except Exception as e:
            sys.stderr.write(f"Warning: Failed to load LoxBerry MQTT Gateway JSON config: {e}\n")

    if mqtt_ini and os.path.exists(mqtt_ini) and not (mqtt_cfg.get("MQTT_USERNAME") and mqtt_cfg.get("MQTT_PASSWORD")):
        try:
            # Hesla smí obsahovat %, interpolace by na nich spadla
            parser = configparser.ConfigParser(interpolation=None)
            parser.read(mqtt_ini)
            ini_dict = {sec: dict(parser[sec]) for sec in parser.sections()}
            _extract_from_dict(ini_dict)
        except Exception as e:
            sys.stderr.write(f"Warning: Failed to load LoxBerry MQTT Gateway INI config: {e}\n")

    return mqtt_cfg
