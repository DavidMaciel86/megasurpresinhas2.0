import json
from datetime import date
from unittest.mock import Mock

import pytest
import requests

from megasurpresinhas2_0.application import history
from megasurpresinhas2_0.domain.models import LOTTERIES, LotteryCode
from megasurpresinhas2_0.infrastructure.alerts import DiscordAlerts
from megasurpresinhas2_0.infrastructure.cache_repository import SEED

MEGA = LOTTERIES[LotteryCode.MEGA_SENA]
LOTO = LOTTERIES[LotteryCode.LOTOFACIL]


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(history, "today", lambda: date(2026, 12, 20))


@pytest.fixture()
def service(app):
    svc = app.extensions["generation_service"]
    svc._provider.session = Mock()
    svc._alerts = DiscordAlerts(None)
    return svc


def rows(rules):
    return json.loads(SEED.read_text(encoding="utf-8"))[rules.code.value]


def response(data, status=200):
    r = requests.Response()
    r.status_code = status
    r._content = json.dumps(data).encode()
    return r


def latest(rules):
    number, day, values = rows(rules)[-1]
    return response(
        {
            "numero": number,
            "tipoJogo": rules.code.name,
            "dataApuracao": date.fromisoformat(day).strftime("%d/%m/%Y"),
            "listaDezenas": [f"{n:02d}" for n in values],
        }
    )


def mirror(rules, data=None):
    return response(
        {
            "schema_version": 1,
            "loteria": rules.code.value,
            "concursos": data if data is not None else rows(rules),
        }
    )


@pytest.mark.parametrize("rules", [MEGA, LOTO])
def test_real_flask_path_and_ttl(service, client, rules):
    get = service._provider.session.get
    get.return_value = latest(rules)
    url = f"/gerar/{rules.code.value}"
    for mode in ("online", "cache"):
        result = client.post(url, data={"games": 1, "picks": rules.picks_min})
        assert result.status_code == 200
        assert f'data-mode="{mode}"' in result.text
        assert str(rows(rules)[-1][0]) in result.text
    assert get.call_count == 1
    assert get.call_args.args[0].endswith("/" + rules.code.value)
    service._cache.ttl = 0
    service._resolve_numbers(rules)
    assert get.call_count == 2


@pytest.mark.parametrize("failure", [403, 429, 503, requests.Timeout(), response({})])
def test_mirror_after_primary_failure(service, failure):
    get = service._provider.session.get
    get.side_effect = [
        response({}, failure) if isinstance(failure, int) else failure,
        mirror(MEGA),
    ]
    numbers, mode, source, _ = service._resolve_numbers(MEGA)
    assert (len(numbers), mode, source) == (60, "online", "GitHub")
    assert get.call_count == 2


def test_complete_one_missing_draw(service):
    data = [[3856, "2026-12-16", list(range(1, 16))]] + rows(LOTO)[:-1]
    service._provider.session.get.side_effect = [latest(LOTO), mirror(LOTO, data)]
    result = service._provider.recent_numbers(LOTO)
    assert result.contest == 3859
    assert result.rows == rows(LOTO)


def test_corrupt_cache_and_cooldown(service, tmp_path, caplog):
    (tmp_path / "megasena.json").write_text("broken")
    get = service._provider.session.get
    get.side_effect = [response({}, 403), requests.Timeout()]
    for _ in range(2):
        result = service._resolve_numbers(MEGA)
        assert result[1:3] == ("cache", "base local")
        assert "Sem atualização" in result[-1]
    assert get.call_count == 2
    assert "http=403" in caplog.text


def test_expired_seed_and_no_providers(service, monkeypatch):
    monkeypatch.setattr(history, "today", lambda: date(2027, 2, 1))
    service._provider.session.get.side_effect = [requests.Timeout(), mirror(LOTO)]
    assert service._resolve_numbers(LOTO)[:3] == ([], "fallback", "uniforme")


def test_no_rollback(service):
    data = [[3856, "2026-12-16", list(range(1, 16))]] + rows(LOTO)[:-1]
    service._provider.session.get.side_effect = [requests.Timeout(), mirror(LOTO, data)]
    assert "3859" in service._resolve_numbers(LOTO)[-1]


@pytest.mark.parametrize(
    "values", [[1] * 6, [1, 2, 3, 4, 5, 61], [1], [True, 2, 3, 4, 5, 6]]
)
def test_bad_draw(service, values):
    data = rows(MEGA)
    data[-1][-1] = values
    service._provider.session.get.side_effect = [requests.Timeout(), mirror(MEGA, data)]
    assert service._resolve_numbers(MEGA)[2] == "base local"


def test_cache_write_error(service):
    service._cache.save = Mock(side_effect=OSError())
    service._provider.session.get.return_value = latest(MEGA)
    assert service._resolve_numbers(MEGA)[1] == "online"


def test_alert_dedup_and_secret(monkeypatch, caplog):
    post = Mock(side_effect=requests.Timeout("secret"))
    monkeypatch.setattr(requests, "post", post)
    alerts = DiscordAlerts("https://example.invalid/secret")
    for _ in range(2):
        alerts.warn("megasena", "cache")
    assert post.call_count == 1
    assert "secret" not in caplog.text
