import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time

from ..application.history import History

SEED = Path(__file__).with_name("seed.json")


class JsonCacheRepository:
    def __init__(self, directory: Path, ttl=3600):
        self.directory = directory
        self.ttl = ttl

    def load(self, rules):
        code = rules.code.value
        for path in (self.directory / f"{code}.json", SEED):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if path == SEED:
                    return History.parse(rules, data[code], "base local"), False
                if data["lottery"] != code or data["source"] not in (
                    "Histórico + Caixa",
                    "GitHub",
                    "GitHub + Caixa",
                ):
                    continue
                history = History.parse(rules, data["rows"], data["source"])
                fresh = 0 <= time() - data["saved"] < self.ttl
                return history, fresh and history.usable(rules)
            except (OSError, KeyError, ValueError, TypeError, OverflowError):
                continue
        return None, False

    def save(self, rules, history):
        code = rules.code.value
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{code}.json"
        data = {
            "lottery": code,
            "saved": time(),
            "source": history.source,
            "rows": history.rows,
        }
        tmp = None
        try:
            with NamedTemporaryFile(
                dir=self.directory, delete=False, mode="w", encoding="utf-8"
            ) as f:
                tmp = Path(f.name)
                json.dump(data, f)
            os.replace(tmp, path)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
