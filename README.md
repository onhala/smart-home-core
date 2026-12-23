# 🏡 SmartHome Core (`smart-home-core`)

Sdílená Python knihovna pro mikroslužby chytrého domu v ekosystému **Loxone**, **LoxBerry**, **HomeKit** a **Scrypted**.

---

## 🚀 Instalace

### Do `requirements.txt` v závislém projektu:
```text
smart-home-core @ https://github.com/onhala/smart-home-core/archive/refs/tags/v1.1.0.tar.gz
```
Archiv na rozdíl od `git+https` nepotřebuje v Docker image ani na LoxBerry nainstalovaný git.

> Na jednom LoxBerry sdílí pluginy systémové balíčky Pythonu. Verze 1.x proto musí zůstat zpětně kompatibilní a plugin si má knihovnu přibalit do svého ZIPu, aby mu ji jiný plugin nepřepsal.

### Pro lokální vývoj (Editable Mode):
```bash
pip install -e /Users/ondre/Projects/smart-home-core
```

---

## 🛠️ Moduly a Funkce

### 1. `smarthome.loxberry`
Automatická detekce prostředí LoxBerry a systémových přihlašovacích údajů k Mosquitto brokeru z `/opt/loxberry/config/system/mqttgateway.json` / `.ini`.

```python
from smarthome.loxberry import get_loxberry_loglevel, get_loxberry_paths, load_loxberry_mqtt_config

paths = get_loxberry_paths("muj-plugin")   # LBPDATA, LBPLOG a LBPCONFIG míří do složek pluginu
mqtt_cfg = load_loxberry_mqtt_config(paths)  # PHP SDK LoxBerry, pak mqttgateway.json a .ini
level = get_loxberry_loglevel("muj-plugin", paths)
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
client.start()        # čeká na broker
# client.start_async() připojuje na pozadí, client.stop() ohlásí offline
```
Hodnoty LWT jdou změnit přes `lwt_online` a `lwt_offline`, změnu spojení hlásí `on_connection_change`.

### 3. `smarthome.health`
Embedded HTTP Server (`/health`, `/status`) a zapisovač `status.json` pro Docker / systemd watchdog.

```python
from smarthome.health import HealthServer, update_status_file

health = HealthServer(port=11088, service_name="my-service")
health.start()

update_status_file("/tmp/status.json", {"custom_metric": 42})
```
Vlastní JSON zapíše atomicky `write_json_atomic(cesta, data)`.

### 4. `smarthome.logs` a `smarthome.config`
```python
from smarthome import parse_bool, setup_logging

log = setup_logging("moje-sluzba", log_file="/var/log/moje-sluzba.log")
debug = parse_bool("yes")
```

---

## 🔖 Automatické verze

Akce `actions/auto-version` vydává verze stejně ve všech repozitářích. Po zeleném CI na hlavní větvi:

1. spočítá verzi z commitů od posledního tagu,
2. zapíše ji do souborů a changelogu,
3. pushne commit i tag najednou a spustí vydání.

| Commit | Verze |
| :--- | :--- |
| `feat!:` nebo `BREAKING CHANGE:` | major |
| `feat:` | minor |
| `fix:`, `perf:`, `refactor:`, `security:`, `revert:` | patch |
| `docs:`, `test:`, `ci:`, `chore:`, `build:` | žádná, počká na další vydání |

Repozitář bez tagů vydá nejdřív verzi, kterou má v souborech. Ručně zvýšená verze se znovu nezvyšuje. Vzor použití je v `.github/workflows/auto-version.yml`, popis vstupů v `actions/auto-version/action.yml`.
