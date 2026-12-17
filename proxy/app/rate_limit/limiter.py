"""Rate limit por IP, ventana fija de 1 hora, para el proxy de SignRead.

Fusión: diseño local (miembro B, rate_limit/limiter.py).

Responsabilidades:
- Ventana fija por IP: contador de generaciones reales en la última hora.
- Límite configurable por variable RATE_LIMIT_PER_HOUR (default 30).
- Las respuestas de caché están exentas: no llaman a hit(), no consumen cupo.
- check(ip) -> bool: True si puede seguir, False si se agotó el cupo.
- hit(ip): incrementa el contador de la IP en la ventana actual.
- retry_after(ip) -> int: segundos hasta que se abra la próxima ventana (cabecera 429).

Estado en memoria (diccionario). Suficiente para un servicio único; si el proxy
escalara a varios instancias, este estado se movería a Redis sin cambiar la API.
"""

import time

RATE_LIMIT_PER_HOUR = int(__import__("os").getenv("RATE_LIMIT_PER_HOUR", "30"))


class RateLimiter:
    """Rate limiter de ventana fija por IP (1 hora)."""

    def __init__(self, limite: int | None = None):
        self.limite = limite if limite is not None else RATE_LIMIT_PER_HOUR
        self._ventanas: dict[str, list[float]] = {}

    def _ventana_actual(self, ip: str) -> list[float]:
        """Devuelve [inicio_ventana, contador] para la IP, creando o reiniciando."""
        ahora = time.time()
        if ip not in self._ventanas:
            self._ventanas[ip] = [ahora, 0]
            return self._ventanas[ip]
        inicio, contador = self._ventanas[ip]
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