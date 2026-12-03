from app.aml.orchestrator import agent
from app.common import service

service.run(agent.app(), agent.PORT)
