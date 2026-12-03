from app.aml.orchestrator import agent
from app.common import service

service.serve(
    "orchestrator",
    agent.PORT,
    agent.SKILLS,
    agent.handle,
    catalogs=agent.CATALOGS,
    routes=agent.ROUTES,
    streaming=True,
)
