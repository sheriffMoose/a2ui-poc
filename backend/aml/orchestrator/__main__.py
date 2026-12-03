from aml.common import service
from aml.orchestrator import agent

service.serve(
    "orchestrator",
    agent.PORT,
    agent.SKILLS,
    agent.handle,
    catalogs=agent.CATALOGS,
    routes=agent.ROUTES,
    streaming=True,
)
