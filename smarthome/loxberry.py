"""
LoxBerry Environment & MQTT Config Loader
=========================================
Automaticky detekuje cestu $LBHOME a načítá přihlašovací údaje
z LoxBerry MQTT Gateway V2 (/opt/loxberry/config/system/mqttgateway.json / .ini).
"""

import os
import sys
import json
from typing import Dict, Any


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


def get_loxberry_paths() -> Dict[str, str]:
    """Detekuje prostředí LoxBerry a vrací systémové cesty."""
    paths = {}
    lb_home = os.environ.get("LBHOME", "/opt/loxberry" if os.path.exists("/opt/loxberry") else None)
    if lb_home and os.path.exists(lb_home):
        paths["LBHOME"] = lb_home
        paths["LBPDATA"] = os.environ.get("LBPDATA", os.path.join(lb_home, "data", "plugins"))
        paths["LBPLOG"] = os.environ.get("LBPLOG", os.path.join(lb_home, "log", "plugins"))
        paths["LBPCONFIG"] = os.environ.get("LBPCONFIG", os.path.join(lb_home, "config", "plugins"))
        paths["LBPMQTT_JSON"] = os.path.join(lb_home, "config", "system", "mqttgateway.json")
        paths["LBPMQTT_INI"] = os.path.join(lb_home, "config", "system", "mqttgateway.ini")
    return paths


def load_loxberry_mqtt_config(paths: Dict[str, str] = None) -> Dict[str, Any]:
    """Načte přihlašovací údaje k LoxBerry Mosquitto brokeru ze systémové konfigurace."""
    if paths is None:
        paths = get_loxberry_paths()

    mqtt_cfg = {}
    mqtt_json = paths.get("LBPMQTT_JSON")
    mqtt_ini = paths.get("LBPMQTT_INI")

    def _extract_from_dict(d: dict):
        entries = list(_walk(d))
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
                else:
                    mqtt_cfg[name] = str(value)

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
            import configparser
            # Hesla smí obsahovat %, interpolace by na nich spadla
            parser = configparser.ConfigParser(interpolation=None)
            parser.read(mqtt_ini)
            ini_dict = {sec: dict(parser[sec]) for sec in parser.sections()}
            _extract_from_dict(ini_dict)
        except Exception as e:
            sys.stderr.write(f"Warning: Failed to load LoxBerry MQTT Gateway INI config: {e}\n")

    return mqtt_cfg
