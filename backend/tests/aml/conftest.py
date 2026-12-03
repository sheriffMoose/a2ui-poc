import pytest

from app.aml.orchestrator import agent, client
from app.common import db


@pytest.fixture(autouse=True)
def aml_db():
    db.conn = db.connect(":memory:")
    agent.ownership.owners.clear()
    yield db.conn
    db.conn = None
    client.transport = None
