"""
SmartHome MQTT Client Wrapper
=============================
Zabezpečuje sjednocené chování pro MQTT v Loxone/HomeKit ekosystému:
1. LWT status (default: <lwt_topic> = offline, retain=True, qos=1)
2. Retain flag na stavových zprávách (state)
3. Automatické vypublikování všech registrovaných stavů po připojení (on_connect broadcast) pro zobrazení v LoxBerry MQTT Gateway UI
4. Exponential backoff pro reconnect smyčku
"""

import time
import logging
from typing import Dict, Any, Callable, Optional, Tuple
import paho.mqtt.client as mqtt

logger = logging.getLogger("SmartHomeMQTT")


class SmartHomeMQTTClient:
    def __init__(
        self,
        client_id: str,
        host: str = "10.0.20.100",
        port: int = 1883,
        username: Optional[str] = None,
        password: Optional[str] = None,
        lwt_topic: Optional[str] = None,
        on_message_callback: Optional[Callable] = None,
        lwt_online: str = "online",
        lwt_offline: str = "offline",
        on_connection_change: Optional[Callable[[bool], None]] = None,
    ):
        self.client_id = client_id
        self.host = host
        self.port = port
        self.lwt_topic = lwt_topic
        self.on_message_callback = on_message_callback
        self.lwt_online = lwt_online
        self.lwt_offline = lwt_offline
        self.on_connection_change = on_connection_change

        # paho-mqtt 2.x chce verzi callback API; VERSION1 odpovídá signaturám z 1.x
        if hasattr(mqtt, "CallbackAPIVersion"):
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=self.client_id)
        else:
            self.client = mqtt.Client(client_id=self.client_id)
        if username:
            self.client.username_pw_set(username, password)

        if self.lwt_topic:
            self.client.will_set(self.lwt_topic, payload=self.lwt_offline, qos=1, retain=True)

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        self._state_cache: Dict[str, Tuple[str, int, bool]] = {}
        self._subscriptions: Dict[str, int] = {}
        self.is_connected = False

    def register_state(self, topic: str, value: Any, retain: bool = True, qos: int = 1):
        """Uloží stav do paměti a publikuje ho do MQTT."""
        val_str = str(value)
        self._state_cache[topic] = (val_str, qos, retain)
        if self.is_connected:
            self.client.publish(topic, payload=val_str, qos=qos, retain=retain)

    def subscribe(self, topic: str, qos: int = 0):
        """Přihlásí k odběru téma."""
        self._subscriptions[topic] = qos
        if self.is_connected:
            self.client.subscribe(topic, qos=qos)

    def publish(self, topic: str, payload: Any, qos: int = 1, retain: bool = True):
        """Publikuje zprávu na zadané téma s retain=True jako výchozí pro stavy."""
        val_str = str(payload)
        # Zprávy bez retain jsou jednorázové události, po reconnectu se neopakují
        if retain:
            self._state_cache[topic] = (val_str, qos, retain)
        if self.is_connected:
            return self.client.publish(topic, payload=val_str, qos=qos, retain=retain)
        return None

    def start(self, async_loop: bool = True):
        """Spustí připojování s exponential backoff reconnect smyčkou."""
        logger.info(f"Připojování k MQTT brokeru {self.host}:{self.port} (Client ID: {self.client_id})...")
        backoff = 1
        while True:
            try:
                self.client.connect(self.host, self.port, keepalive=60)
                if async_loop:
                    self.client.loop_start()
                break
            except Exception as e:
                logger.error(f"MQTT Připojení selhalo: {e}. Opakování za {backoff}s...")
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)

    def start_async(self):
        """Připojuje se na pozadí a neblokuje; výpadek brokeru při startu službu nezastaví."""
        logger.info(f"Připojování k MQTT brokeru {self.host}:{self.port} na pozadí (Client ID: {self.client_id})")
        self.client.reconnect_delay_set(min_delay=1, max_delay=60)
        self.client.connect_async(self.host, self.port, keepalive=60)
        self.client.loop_start()

    def stop(self):
        """Ohlásí offline a odpojí se. Při řádném odpojení broker LWT sám neposílá."""
        if self.is_connected and self.lwt_topic:
            info = self.client.publish(self.lwt_topic, payload=self.lwt_offline, qos=1, retain=True)
            try:
                info.wait_for_publish(timeout=2)
            except (RuntimeError, ValueError) as e:
                logger.warning(f"Stav offline se nepodařilo odeslat: {e}")
        self.client.disconnect()
        self.client.loop_stop()
        self.is_connected = False

    def _notify_connection(self, connected: bool):
        if self.on_connection_change:
            try:
                self.on_connection_change(connected)
            except Exception as e:
                logger.error(f"Chyba v on_connection_change callbacku: {e}")

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info(f"✅ MQTT Broker {self.host} úspěšně připojen!")
            self.is_connected = True

            # 1. LWT Online status
            if self.lwt_topic:
                self.client.publish(self.lwt_topic, payload=self.lwt_online, qos=1, retain=True)

            # 2. Obnovení odběrů
            for topic, qos in list(self._subscriptions.items()):
                self.client.subscribe(topic, qos=qos)

            # 3. Broadcast všech stavů pro LoxBerry MQTT Gateway UI
            self._broadcast_all_cached_states()
            self._notify_connection(True)
        else:
            logger.error(f"MQTT Connect selhal s kódem {rc}")
            self.is_connected = False

    def _on_disconnect(self, client, userdata, rc):
        logger.warning(f"⚠️ MQTT odpojeno (rc={rc}).")
        self.is_connected = False
        self._notify_connection(False)

    def _on_message(self, client, userdata, msg):
        if self.on_message_callback:
            try:
                self.on_message_callback(msg.topic, msg.payload.decode("utf-8").strip())
            except Exception as e:
                logger.error(f"Chyba v on_message callbacku: {e}")

    def _broadcast_all_cached_states(self):
        """Vypublikuje všechny uložené stavy do MQTT po opätovném připojení."""
        logger.info("📢 Broadcast stavů všech registrovaných témat pro LoxBerry Gateway UI...")
        for topic, (val, qos, retain) in list(self._state_cache.items()):
            self.client.publish(topic, payload=val, qos=qos, retain=retain)
