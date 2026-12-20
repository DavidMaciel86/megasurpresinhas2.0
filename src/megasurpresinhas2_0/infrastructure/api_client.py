import logging
from datetime import date

import requests

from ..application.history import History, validate_draw
from ..domain.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)
MIRROR = "https://raw.githubusercontent.com/edxgar48/rust_spider_dados/main/v1"
ERRORS = (
    requests.RequestException,
    ValueError,
    TypeError,
    KeyError,
    OverflowError,
    IndexError,
)


class LotteryApiClient:
    def __init__(self, base_url, timeout, session=None):
        self.base = base_url
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update(
            {"Accept": "application/json", "User-Agent": "MegaSurpresinhas2/2.0"}
        )

    def _get(self, url):
        response = self.session.get(url, timeout=self.timeout, allow_redirects=False)
        response.raise_for_status()
        return response.json()

    def _latest(self, rules):
        code = rules.code.value
        url = f"{self.base}/{code}"
        data = self._get(url)
        if (
            data["tipoJogo"] != rules.code.name
            or type(data["numero"]) is not int
            or data["numero"] < 1
        ):
            raise ValueError("Concurso inválido")
        day = date.fromisoformat("-".join(reversed(data["dataApuracao"].split("/"))))
        values = data["listaDezenas"]
        if not isinstance(values, list) or not all(
            isinstance(x, str) and x.isdecimal() for x in values
        ):
            raise ValueError("Formato inválido")
        return [
            data["numero"],
            day.isoformat(),
            validate_draw(rules, list(map(int, values))),
        ]

    @staticmethod
    def _log(code, source, exc):
        status = getattr(getattr(exc, "response", None), "status_code", "-")
        logger.warning(
            "modalidade=%s origem=%s erro=%s http=%s",
            code,
            source,
            type(exc).__name__,
            status,
        )

    def recent_numbers(self, rules, cached=None):
        code = rules.code.value
        latest = None
        try:
            latest = self._latest(rules)
            if cached and latest[0] in (cached.contest, cached.contest + 1):
                rows = cached.rows[:-1] if latest[0] == cached.contest else cached.rows
                result = History.parse(rules, rows + [latest], "Histórico + Caixa")
                if result.usable(rules):
                    return result
        except ERRORS as exc:
            self._log(code, "primaria", exc)
            latest = None

        try:
            data = self._get(f"{MIRROR}/{code}/historico.json")
            if data["schema_version"] != 1 or data["loteria"] != code:
                raise ValueError("Histórico incompatível")
            rows = data["concursos"]
            history = History.parse(rules, rows, "GitHub")
            if latest and latest[0] == history.contest:
                history = History.parse(
                    rules, history.rows[:-1] + [latest], "GitHub + Caixa"
                )
            elif latest and latest[0] == history.contest + 1:
                history = History.parse(
                    rules, history.rows + [latest], "GitHub + Caixa"
                )
            if cached and history.contest < cached.contest:
                raise ValueError("Regressão de concurso")
            if not history.usable(rules):
                raise ValueError("Histórico expirado")
            return history
        except ERRORS as exc:
            self._log(code, "github", exc)
            raise ExternalServiceError(
                "Não foi possível atualizar os concursos."
            ) from exc
