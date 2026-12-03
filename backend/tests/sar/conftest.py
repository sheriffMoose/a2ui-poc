import pytest

from app.sar import actions, store, tools


@pytest.fixture(autouse=True)
def db():
    actions._seen_errors.clear()  # the renderer-error dedupe set is module-global
    tools.conn = store.init_db(":memory:")
    yield tools.conn
    tools.conn = None
