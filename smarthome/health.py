"""
Healthcheck HTTP Server & Status File Exporter
==============================================
Poskytuje HTTP /health a /status rozhraní pro Docker/systemd watchdog a zapisuje status.json.
"""

import os
import time
import json
import logging
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Dict, Any

logger = logging.getLogger("SmartHomeHealth")

# Globální stav služby
_STATUS_DATA: Dict[str, Any] = {
    "status": "ok",
    "service": "unknown",
    "version": "1.0.0",
    "uptime_seconds": 0,
    "start_time": time.time(),
}


def update_status_file(file_path: str = "/tmp/status.json", extra_data: Dict[str, Any] = None):
    """Aktualizuje a zapíše stavový JSON soubor pro watchdog."""
    if extra_data:
        _STATUS_DATA.update(extra_data)

    _STATUS_DATA["uptime_seconds"] = int(time.time() - _STATUS_DATA.get("start_time", time.time()))

    try:
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(_STATUS_DATA, f, indent=2)
    except Exception as e:
        logger.warning(f"Nelze zapsat status soubor {file_path}: {e}")


class HealthHTTPHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ["/health", "/status", "/status.json"]:
            _STATUS_DATA["uptime_seconds"] = int(time.time() - _STATUS_DATA.get("start_time", time.time()))
            body = json.dumps(_STATUS_DATA, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass  # Tichý režim


class HealthServer:
    def __init__(self, port: int = 11088, service_name: str = "smarthome-service", version: str = "1.0.0"):
        self.port = port
        _STATUS_DATA["service"] = service_name
        _STATUS_DATA["version"] = version
        _STATUS_DATA["start_time"] = time.time()

    def start(self, daemon: bool = True):
        """Spustí HTTP server na pozadí."""
        def _run():
            try:
                server = HTTPServer(("0.0.0.0", self.port), HealthHTTPHandler)
                logger.info(f"Healthcheck HTTP Server spuštěn na portu {self.port}")
                server.serve_forever()
            except Exception as e:
                logger.error(f"Healthcheck HTTP Server selhal na portu {self.port}: {e}")

        t = threading.Thread(target=_run, daemon=daemon)
        t.start()
        return t
