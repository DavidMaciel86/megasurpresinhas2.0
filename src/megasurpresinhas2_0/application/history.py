from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from ..domain.models import LotteryRules


def today():
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


@dataclass(frozen=True)
class History:
    contest: int
    drawn: date
    numbers: list[int]
    source: str
    rows: list

    @classmethod
    def parse(cls, rules: LotteryRules, rows, source):
        """Recebe concursos em ordem crescente. Nunca aceita uma janela parcial."""
        if not isinstance(rows, list) or len(rows) < rules.recent_draws:
            raise ValueError("Histórico incompleto")
        numbers = []
        previous = None
        for contest, day, values in rows[-rules.recent_draws :]:
            drawn = date.fromisoformat(day)
            if type(contest) is not int or contest < 1 or drawn > today():
                raise ValueError("Concurso inválido")
            if previous and (contest != previous[0] + 1 or drawn <= previous[1]):
                raise ValueError("Concursos fora de sequência")
            numbers.extend(validate_draw(rules, values))
            previous = contest, drawn
        return cls(contest, drawn, numbers, source, rows[-rules.recent_draws :])

    def usable(self, rules):
        # A pausa de fim de ano da Mega-Sena pode ultrapassar duas semanas.
        limit = 21 if rules.code.value == "megasena" else 7
        return 0 <= (today() - self.drawn).days <= limit


def validate_draw(rules, values):
    if not isinstance(values, list) or len(values) != rules.picks_min:
        raise ValueError("Quantidade inválida")
    if any(
        type(x) is not int or not rules.number_min <= x <= rules.number_max
        for x in values
    ):
        raise ValueError("Dezena inválida")
    if len(set(values)) != len(values):
        raise ValueError("Dezenas repetidas")
    return values
