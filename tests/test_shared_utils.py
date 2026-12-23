import json
import logging
import os
from unittest.mock import MagicMock

import pytest

from smarthome import loxberry
from smarthome.config import parse_bool
from smarthome.health import write_json_atomic
from smarthome.logs import setup_logging
from smarthome.mqtt import SmartHomeMQTTClient


@pytest.fixture
def lbhome(tmp_path, monkeypatch):
    for name in ("LBHOME", "LBPDATA", "LBPLOG", "LBPCONFIG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LBHOMEDIR", str(tmp_path))
    (tmp_path / "config" / "system").mkdir(parents=True)
    (tmp_path / "data" / "system").mkdir(parents=True)
    return tmp_path


def _gateway(lbhome, data):
    (lbhome / "config" / "system" / "mqttgateway.json").write_text(json.dumps(data))


def test_plugin_paths(lbhome, monkeypatch):
    assert loxberry.get_loxberry_paths()["LBPDATA"] == str(lbhome / "data" / "plugins")
    monkeypatch.setenv("LBPLOG", "/logs/demo/")
    monkeypatch.setenv("LBPCONFIG", "/cfg")
    paths = loxberry.get_loxberry_paths("demo")
    assert paths["LBPDATA"] == str(lbhome / "data" / "plugins" / "demo")
    assert paths["LBPLOG"] == "/logs/demo"
    assert paths["LBPCONFIG"] == "/cfg/demo"


def test_sdk_wins_over_file(lbhome, monkeypatch):
    _gateway(lbhome, {"Main": {"brokeraddress": "old.invalid"}, "Credentials": {"brokeruser": "old"}})
    monkeypatch.setattr(loxberry, "_sdk_connection_details", lambda: {
        "brokeraddress": "new.invalid:1884", "brokerhost": "new.invalid", "brokerport": "1884",
        "brokeruser": "u", "brokerpass": "example"})
    assert loxberry.load_loxberry_mqtt_config() == {
        "MQTT_HOST": "new.invalid", "MQTT_PORT": 1884, "MQTT_USERNAME": "u", "MQTT_PASSWORD": "example"}


def test_file_is_used_without_sdk(lbhome, monkeypatch):
    _gateway(lbhome, {"Main": {"brokeraddress": "broker.invalid:1885"},
                      "Credentials": {"brokeruser": "u", "brokerpass": "example"}})
    monkeypatch.setattr(loxberry.subprocess, "run", MagicMock(side_effect=FileNotFoundError))
    assert loxberry.load_loxberry_mqtt_config() == {
        "MQTT_HOST": "broker.invalid", "MQTT_PORT": 1885, "MQTT_USERNAME": "u", "MQTT_PASSWORD": "example"}


@pytest.mark.parametrize("stdout,code", [("", 0), ("not json", 0), ("[]", 0), ("{}", 255)])
def test_broken_sdk_output_is_ignored(monkeypatch, stdout, code):
    monkeypatch.setattr(loxberry.subprocess, "run", lambda *a, **k: MagicMock(stdout=stdout, returncode=code))
    assert loxberry._sdk_connection_details() == {}


@pytest.mark.parametrize("value,expected", [
    ("3", logging.ERROR), (4, logging.WARNING), ("6", logging.INFO), (7, logging.DEBUG), (-1, None), ("x", None)])
def test_loglevel(lbhome, value, expected):
    db = {"plugins": {"a": {"name": "other", "loglevel": 7}, "b": {"name": "demo", "loglevel": value}}}
    (lbhome / "data" / "system" / "plugindatabase.json").write_text(json.dumps(db))
    assert loxberry.get_loxberry_loglevel("demo") == expected


def test_loglevel_without_loxberry():
    assert loxberry.get_loxberry_loglevel("demo", {}) is None


def test_parse_bool():
    assert all(parse_bool(v) for v in (True, "true", "1", 1, " Yes ", "ON"))
    assert not any(parse_bool(v) for v in (False, None, "", "0", 0, "no", "off"))


def test_atomic_write_keeps_old_file_on_error(tmp_path):
    path = tmp_path / "sub" / "status.json"
    write_json_atomic(str(path), {"a": 1})
    with pytest.raises(TypeError):
        write_json_atomic(str(path), {"a": object()})
    assert json.loads(path.read_text()) == {"a": 1}
    assert os.listdir(str(path.parent)) == ["status.json"]
    assert path.stat().st_mode & 0o777 == 0o644


def test_logging_is_not_duplicated(tmp_path):
    path = tmp_path / "log" / "a.log"
    for _ in range(2):
        log = setup_logging("smarthome-test", str(path))
    log.info("hello")
    assert path.read_text().count("hello") == 1


def test_logging_survives_unwritable_file(tmp_path):
    (tmp_path / "file").write_text("")
    log = setup_logging("smarthome-test-2", str(tmp_path / "file" / "a.log"))
    assert len(log.handlers) == 1


def _client(**kwargs):
    client = SmartHomeMQTTClient("t", host="broker.invalid", lwt_topic="t/online", **kwargs)
    client.client = MagicMock()
    return client


def test_custom_lwt_and_connection_callback():
    changes = []
    client = _client(lwt_online="1", lwt_offline="0", on_connection_change=changes.append)
    client._on_connect(None, None, None, 0)
    client.client.publish.assert_called_with("t/online", payload="1", qos=1, retain=True)
    client._on_disconnect(None, None, 1)
    assert changes == [True, False]


def test_start_async_does_not_block():
    client = _client()
    client.start_async()
    client.client.connect_async.assert_called_once_with("broker.invalid", 1883, keepalive=60)
    client.client.connect.assert_not_called()
    client.client.loop_start.assert_called_once_with()


def test_stop_reports_offline():
    client = _client()
    client.is_connected = True
    client.stop()
    client.client.publish.assert_called_once_with("t/online", payload="offline", qos=1, retain=True)
    client.client.disconnect.assert_called_once_with()
    client.client.loop_stop.assert_called_once_with()
