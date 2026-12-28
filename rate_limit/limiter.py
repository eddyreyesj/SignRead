"""Rate limit por IP, ventana fija de 1 hora, para el proxy de SignRead.

Responsabilidades (miembro B, tarea #3):
- Ventana fija por IP: contador de generaciones reales en la última hora.
- Límite configurable por variable RATE_LIMIT_PER_HOUR (default 30).
- Las respuestas de caché están exentas: no llaman a hit(), no consumen cupo.
- check(ip) -> bool: True si puede seguir, False si se agotó el cupo.
- hit(ip): incrementa el contador de la IP en la ventana actual.
- retry_after(ip) -> int: segundos hasta que se abra la próxima ventana (cabecera 429).

Estado en memoria (diccionario). Suficiente para un servicio único; si el proxy
escalara a varios instancias, este estado se movería a Redis sin cambiar la API.
"""

from __future__ import annotations

import os
import time
from collections import defaultdict


def _limite_por_hora() -> int:
    return int(os.getenv("RATE_LIMIT_PER_HOUR", "30"))


class RateLimiter:
    """Ventana fija de 1 hora (3600 s) por IP."""

    def __init__(self, limite_por_hora: int | None = None) -> None:
        self.limite = limite_por_hora if limite_por_hora is not None else _limite_por_hora()
        # {ip: [timestamp_inicio_ventana, contador]}
        self._ventanas: dict[str, list] = defaultdict(lambda: [0.0, 0])

    def _ventana_actual(self, ip: str) -> list:
        inicio, contador = self._ventanas[ip]
        ahora = time.time()
        if ahora - inicio >= 3600.0:
            # Ventana expirada: reiniciar.
            self._ventanas[ip] = [ahora, 0]
            return self._ventanas[ip]
        return [inicio, contador]

    def check(self, ip: str) -> bool:
        """True si la IP aún tiene cupo en la ventana actual."""
        _, contador = self._ventana_actual(ip)
        return contador < self.limite

    def hit(self, ip: str) -> None:
        """Registra una generación real (no caché) para la IP."""
        inicio, contador = self._ventana_actual(ip)
        self._ventanas[ip] = [inicio, contador + 1]

    def retry_after(self, ip: str) -> int:
        """Segundos restantes hasta que se reinicie la ventana de la IP."""
        inicio, _ = self._ventana_actual(ip)
        return max(0, int(3600.0 - (time.time() - inicio)))


# Instancia singleton para usar desde el middleware de FastAPI.
limiter = RateLimiter()
