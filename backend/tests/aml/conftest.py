import pytest

from aml.common import db
from aml.orchestrator import agent, client


@pytest.fixture(autouse=True)
def aml_db():
    db.conn = db.connect(":memory:")
    agent.ownership.owners.clear()
    yield db.conn
    db.conn = None
    client.transport = None
