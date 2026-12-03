import pytest

from app.sar import store, tools


@pytest.fixture(autouse=True)
def db():
    tools.conn = store.init_db(":memory:")
    yield tools.conn
    tools.conn = None
