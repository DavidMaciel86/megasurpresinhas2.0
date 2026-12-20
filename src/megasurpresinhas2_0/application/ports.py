from typing import Protocol

from ..domain.models import LotteryRules
from .history import History


class ResultProvider(Protocol):
    def recent_numbers(
        self, rules: LotteryRules, cached: History | None
    ) -> History: ...


class CacheRepository(Protocol):
    def load(self, rules: LotteryRules) -> tuple[History | None, bool]: ...
    def save(self, rules: LotteryRules, history: History) -> None: ...
