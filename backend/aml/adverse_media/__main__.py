from aml.adverse_media import agent
from aml.common import service

service.serve("adverse_media", agent.PORT, agent.SKILLS, agent.handle)
