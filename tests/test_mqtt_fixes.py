from unittest.mock import MagicMock, patch

import paho.mqtt.client as paho

from smarthome.mqtt import SmartHomeMQTTClient


def _connected_client():
    with patch("paho.mqtt.client.Client"):
        client = SmartHomeMQTTClient(client_id="test")
    client._on_connect(client.client, None, None, 0)
    return client


def _reconnect(client):
    client.client.reset_mock()
    client._on_disconnect(client.client, None, 1)
    client._on_connect(client.client, None, None, 0)


def _published(client):
    return [(c.args[0], c.kwargs) for c in client.client.publish.call_args_list]


def test_non_retained_publish_is_not_replayed_after_reconnect():
    client = _connected_client()
    client.publish("demo/button", "pressed", retain=False)
    _reconnect(client)
    assert _published(client) == []


def test_non_retained_publish_keeps_previous_state():
    client = _connected_client()
    client.register_state("demo/lock", "LOCKED")
    client.publish("demo/lock", "pulse", retain=False)
    _reconnect(client)
    assert _published(client) == [("demo/lock", {"payload": "LOCKED", "qos": 1, "retain": True})]


def test_rebroadcast_keeps_qos_and_retain():
    client = _connected_client()
    client.register_state("demo/a", "1", retain=False, qos=0)
    client.publish("demo/b", "2", qos=2)
    _reconnect(client)
    assert _published(client) == [
        ("demo/a", {"payload": "1", "qos": 0, "retain": False}),
        ("demo/b", {"payload": "2", "qos": 2, "retain": True}),
    ]


def test_state_registered_during_broadcast_does_not_break_it():
    client = _connected_client()
    client.register_state("demo/a", "1")
    client.register_state("demo/b", "2")

    def register_more(*args, **kwargs):
        client._state_cache["demo/c"] = ("3", 1, True)

    client.client.publish.side_effect = register_more
    client._broadcast_all_cached_states()


def test_subscription_qos_survives_reconnect():
    client = _connected_client()
    client.subscribe("demo/cmd", qos=1)
    _reconnect(client)
    client.client.subscribe.assert_called_once_with("demo/cmd", qos=1)


def test_constructor_works_with_paho_2_signature(monkeypatch):
    """paho-mqtt 2.0.0 vyžaduje callback_api_version jako první argument."""
    created = {}

    def fake_client(callback_api_version, client_id=""):
        created.update(version=callback_api_version, client_id=client_id)
        return MagicMock()

    version = MagicMock()
    monkeypatch.setattr(paho, "CallbackAPIVersion", version, raising=False)
    monkeypatch.setattr(paho, "Client", fake_client)

    SmartHomeMQTTClient(client_id="test")

    assert created == {"version": version.VERSION1, "client_id": "test"}


def test_constructor_works_with_paho_1_signature(monkeypatch):
    created = {}

    def fake_client(client_id=""):
        created.update(client_id=client_id)
        return MagicMock()

    monkeypatch.delattr(paho, "CallbackAPIVersion", raising=False)
    monkeypatch.setattr(paho, "Client", fake_client)

    SmartHomeMQTTClient(client_id="test")

    assert created == {"client_id": "test"}
