from datetime import UTC, datetime

import pytest

from clips.core.config import load_config
from clips.core.db import open_db


@pytest.fixture
def cfg(tmp_path):
    c = load_config()
    # Tests laufen immer im Testbetrieb, egal was in config.yaml steht (dort ist echtes Posten an)
    return c.model_copy(update={"data_dir": tmp_path / "data", "publish": c.publish.model_copy(update={"live": False})})


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "data" / "clips.db"


@pytest.fixture
def conn(db_path):
    c = open_db(db_path)
    yield c
    c.close()


@pytest.fixture
def now():
    return datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
