from app.aml.screening import agent
from app.common import service

service.serve("screening", agent.PORT, agent.SKILLS, agent.handle)
