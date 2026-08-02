import os
import json
import urllib.request
import pytest
from unittest.mock import MagicMock, patch
from smarthome.loxberry import get_loxberry_paths, load_loxberry_mqtt_config
from smarthome.health import HealthServer, update_status_file
from smarthome.mqtt import SmartHomeMQTTClient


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


@patch("paho.mqtt.client.Client")
def test_mqtt_client_initialization_and_broadcast(mock_paho):
    client = SmartHomeMQTTClient(
        client_id="test_client",
        host="10.0.20.100",
        lwt_topic="hk/cam/bridge/status"
    )

    client.register_state("hk/cam/vchod/power/state", "OFF")
    client.register_state("hk/cam/vchod/brightness/state", "0")

    # Simulate on_connect event
    client._on_connect(client.client, None, None, 0)

    assert client.is_connected is True
    # Verify that LWT online and states were broadcasted
    assert client.client.publish.called


def test_health_server_endpoint():
    server = HealthServer(port=11089, service_name="test-service")
    server.start(daemon=True)

    # Allow server thread to bind
    import time
    time.sleep(0.2)

    try:
        req = urllib.request.urlopen("http://127.0.0.1:11089/health")
        assert req.status == 200
        data = json.loads(req.read().decode("utf-8"))
        assert data.get("service") == "test-service"
        assert data.get("status") == "ok"
    except Exception as e:
        pytest.fail(f"Health server request failed: {e}")
