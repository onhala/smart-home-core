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
        user_keys = ["brokeruser", "mqttuser", "user", "username", "BrokerUser", "MQTTUser"]
        pass_keys = ["brokerpass", "mqttpass", "pass", "password", "BrokerPass", "MQTTPass"]
        host_keys = ["brokeraddress", "mqttserver", "server", "host", "BrokerAddress", "MQTTServer"]
        port_keys = ["brokerport", "mqttport", "port", "BrokerPort", "MQTTPort"]

        for k, v in d.items():
            if isinstance(v, dict):
                _extract_from_dict(v)
            else:
                if k in user_keys and v and "MQTT_USERNAME" not in mqtt_cfg:
                    mqtt_cfg["MQTT_USERNAME"] = str(v)
                if k in pass_keys and v and "MQTT_PASSWORD" not in mqtt_cfg:
                    mqtt_cfg["MQTT_PASSWORD"] = str(v)
                if k in host_keys and v and "MQTT_HOST" not in mqtt_cfg:
                    mqtt_cfg["MQTT_HOST"] = str(v)
                if k in port_keys and v and "MQTT_PORT" not in mqtt_cfg:
                    try:
                        mqtt_cfg["MQTT_PORT"] = int(v)
                    except ValueError:
                        pass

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
            parser = configparser.ConfigParser()
            parser.read(mqtt_ini)
            ini_dict = {sec: dict(parser[sec]) for sec in parser.sections()}
            _extract_from_dict(ini_dict)
        except Exception as e:
            sys.stderr.write(f"Warning: Failed to load LoxBerry MQTT Gateway INI config: {e}\n")

    return mqtt_cfg
