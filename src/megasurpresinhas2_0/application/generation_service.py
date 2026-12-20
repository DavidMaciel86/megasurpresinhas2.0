import logging
from time import monotonic

from megasurpresinhas2_0.domain.exceptions import ExternalServiceError
from megasurpresinhas2_0.domain.generator import WeightedGameGenerator
from megasurpresinhas2_0.domain.models import LOTTERIES, GenerationResult

from .dto import GenerateGamesRequest
from .ports import CacheRepository, ResultProvider


class GenerationService:
    """
    Orquestra o caso de uso de geração de jogos.

    Coordena a obtenção dos dados históricos, o uso de cache como contingência
    e a geração dos jogos conforme as regras da loteria selecionada.
    """

    def __init__(
        self,
        provider: ResultProvider,
        cache: CacheRepository,
        generator: WeightedGameGenerator,
        logger=None,
        alerts=None,
    ) -> None:
        self._provider = provider
        self._cache = cache
        self._generator = generator
        self._logger = logger or logging.getLogger(__name__)
        self._alerts = alerts
        self._retry_at = {}

    def execute(self, request: GenerateGamesRequest) -> GenerationResult:
        """
        Executa a geração de jogos a partir dos parâmetros da requisição.

        Retorna o resultado com os jogos gerados e informações sobre a origem
        dos dados utilizados na geração.
        """

        rules = LOTTERIES[request.lottery]
        rules.validate(request.games, request.picks)
        numbers, mode, source, message = self._resolve_numbers(rules)
        games = self._generator.generate(rules, request.games, request.picks, numbers)
        return GenerationResult(games, mode, source, message)

    def _resolve_numbers(self, rules):
        cached, fresh = self._cache.load(rules)
        code = rules.code.value
        if fresh:
            return self._result(cached, "cache")
        if monotonic() >= self._retry_at.get(code, 0):
            try:
                history = self._provider.recent_numbers(rules, cached)
            except ExternalServiceError:
                self._retry_at[code] = monotonic() + 60
                self._logger.warning(
                    "Sem atualização para %s. Nova tentativa em 60 s.", code
                )
            else:
                try:
                    self._cache.save(rules, history)
                except OSError:
                    self._logger.warning("Falha ao gravar cache de %s.", code)
                if history.source == "GitHub" and self._alerts:
                    self._alerts.warn(code, "histórico alternativo")
                return self._result(history, "online")
        if cached and cached.usable(rules):
            if self._alerts:
                self._alerts.warn(code, "cache de reserva")
            return self._result(cached, "cache", "Sem atualização. ")
        if self._alerts:
            self._alerts.warn(code, "distribuição uniforme")
        return (
            [],
            "fallback",
            "uniforme",
            "API e cache indisponíveis. Usando distribuição uniforme.",
        )

    @staticmethod
    def _result(history, mode, prefix=""):
        message = f"{prefix}Ponderação até o concurso {history.contest} ({history.drawn:%d/%m/%Y}). Fonte: {history.source}."
        if history.source == "GitHub":
            message += " O histórico alternativo pode estar defasado."
        return history.numbers, mode, history.source, message
