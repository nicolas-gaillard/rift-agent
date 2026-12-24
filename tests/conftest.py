import os
from pathlib import Path

import pytest

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from rift_agent.db import connect
from rift_agent.ingest import ingest_rules

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def con():
    con = connect(":memory:")
    ingest_rules(con)
    path = str(FIXTURES / "cards_sample.json").replace("'", "''")
    con.execute(f"CREATE TABLE cards AS SELECT * FROM read_json_auto('{path}')")
    yield con
    con.close()
