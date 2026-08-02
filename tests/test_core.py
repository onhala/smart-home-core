import os
import json
import pytest
from smarthome.loxberry import get_loxberry_paths, load_loxberry_mqtt_config
from smarthome.health import HealthServer, update_status_file


def test_get_loxberry_paths_non_loxberry():
    paths = get_loxberry_paths()
    assert isinstance(paths, dict)


def test_load_loxberry_mqtt_config_mock(tmp_path):
    mock_json = tmp_path / "mqttgateway.json"
    mock_json.write_text(json.dumps({
        "credentials": {
            "brokeraddress": "10.0.20.100",
            "brokerport": 1883,
            "brokeruser": "loxberry",
            "brokerpass": "secret"
        }
    }))

    paths = {"LBPMQTT_JSON": str(mock_json)}
    cfg = load_loxberry_mqtt_config(paths)

    assert cfg.get("MQTT_HOST") == "10.0.20.100"
    assert cfg.get("MQTT_PORT") == 1883
    assert cfg.get("MQTT_USERNAME") == "loxberry"
    assert cfg.get("MQTT_PASSWORD") == "secret"


def test_update_status_file(tmp_path):
    status_file = tmp_path / "status.json"
    update_status_file(str(status_file), {"test_key": "ok"})

    assert status_file.exists()
    data = json.loads(status_file.read_text())
    assert data.get("test_key") == "ok"
    assert "uptime_seconds" in data
