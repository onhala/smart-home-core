# 🏡 SmartHome Core (`smart-home-core`)

Sdílená Python knihovna pro mikroslužby chytrého domu v ekosystému **Loxone**, **LoxBerry**, **HomeKit** a **Scrypted**.

---

## 🚀 Instalace

### Do `requirements.txt` v závislém projektu:
```text
git+https://github.com/onhala/smart-home-core.git@v1.0.0
```

### Pro lokální vývoj (Editable Mode):
```bash
pip install -e /Users/ondre/Projects/smart-home-core
```

---

## 🛠️ Moduly a Funkce

### 1. `smarthome.loxberry`
Automatická detekce prostředí LoxBerry a systémových přihlašovacích údajů k Mosquitto brokeru z `/opt/loxberry/config/system/mqttgateway.json` / `.ini`.

```python
from smarthome.loxberry import load_loxberry_mqtt_config, get_loxberry_paths

paths = get_loxberry_paths()
mqtt_cfg = load_loxberry_mqtt_config(paths)
```

### 2. `smarthome.mqtt`
Sjednocený MQTT klient:
- LWT status (`retain=True`, `qos=1`)
- Automatic State Broadcast po přihlášení k brokeru (pro zobrazení témat v LoxBerry MQTT Gateway Inbound UI)
- `retain=True` na stavových zprávách
- Exponential backoff reconnect

```python
from smarthome.mqtt import SmartHomeMQTTClient

client = SmartHomeMQTTClient(
    client_id="my_service",
    host="10.0.20.100",
    lwt_topic="hk/cam/bridge/status"
)
client.register_state("hk/cam/vchod/power/state", "OFF")
client.start()
```

### 3. `smarthome.health`
Embedded HTTP Server (`/health`, `/status`) a zapisovač `status.json` pro Docker / systemd watchdog.

```python
from smarthome.health import HealthServer, update_status_file

health = HealthServer(port=11088, service_name="my-service")
health.start()

update_status_file("/tmp/status.json", {"custom_metric": 42})
```
