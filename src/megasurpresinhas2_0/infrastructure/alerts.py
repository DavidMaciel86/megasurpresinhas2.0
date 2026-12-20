import logging
from time import monotonic

import requests


class DiscordAlerts:
    """Webhook opcional. Não registra URL, corpo da resposta ou dados de usuários."""

    def __init__(self, webhook):
        self.webhook = webhook
        self.last = {}

    def warn(self, code, mode):
        now = monotonic()
        if not self.webhook or now - self.last.get((code, mode), -3600) < 3600:
            return
        self.last[code, mode] = now
        try:
            response = requests.post(
                self.webhook,
                json={"content": f"MegaSurpresinhas • {code} • contingência: {mode}"},
                timeout=(1, 2),
                allow_redirects=False,
            )
            response.raise_for_status()
        except requests.RequestException:
            logging.getLogger(__name__).warning("Falha ao notificar o Discord.")
