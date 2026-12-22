import json

from smarthome.loxberry import load_loxberry_mqtt_config


def _load_json(tmp_path, data):
    path = tmp_path / "mqttgateway.json"
    path.write_text(json.dumps(data))
    return load_loxberry_mqtt_config({"LBPMQTT_JSON": str(path)})


def _load_ini(tmp_path, text):
    path = tmp_path / "mqttgateway.ini"
    path.write_text(text)
    return load_loxberry_mqtt_config({"LBPMQTT_INI": str(path)})


def test_password_with_percent_sign_in_ini(tmp_path):
    cfg = _load_ini(tmp_path, "[MAIN]\nbrokeruser=user\nbrokerpass=a%b%%c\n")
    assert cfg == {"MQTT_USERNAME": "user", "MQTT_PASSWORD": "a%b%%c"}


def test_foreign_section_does_not_override_mqtt_section(tmp_path):
    cfg = _load_json(tmp_path, {
        "Timeserver": {"server": "ntp.example.invalid", "port": 80},
        "Mqtt": {"Brokerhost": "broker.example.invalid", "Brokerport": "1883"},
    })
    assert cfg == {"MQTT_HOST": "broker.example.invalid", "MQTT_PORT": 1883}


def test_foreign_section_does_not_fill_missing_mqtt_values(tmp_path):
    cfg = _load_json(tmp_path, {
        "Webserver": {"host": "web.example.invalid", "port": 80, "user": "admin"},
        "Mqtt": {"Brokeruser": "user"},
    })
    assert cfg == {"MQTT_USERNAME": "user"}


def test_specific_key_wins_over_generic_key(tmp_path):
    cfg = _load_json(tmp_path, {"Mqtt": {"port": 9001, "brokerport": 1883}})
    assert cfg == {"MQTT_PORT": 1883}


def test_credentials_section_is_still_used(tmp_path):
    cfg = _load_json(tmp_path, {
        "credentials": {"user": "user", "pass": "example"},
        "Mqtt": {"Brokerhost": "broker.example.invalid"},
    })
    assert cfg == {
        "MQTT_HOST": "broker.example.invalid",
        "MQTT_USERNAME": "user",
        "MQTT_PASSWORD": "example",
    }


def test_generic_keys_work_without_mqtt_section(tmp_path):
    cfg = _load_json(tmp_path, {"main": {"server": "broker.example.invalid", "port": 1883}})
    assert cfg == {"MQTT_HOST": "broker.example.invalid", "MQTT_PORT": 1883}
