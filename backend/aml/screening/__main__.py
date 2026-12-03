from aml.common import service
from aml.screening import agent

service.serve("screening", agent.PORT, agent.SKILLS, agent.handle)
