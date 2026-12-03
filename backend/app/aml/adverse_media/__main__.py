from app.aml.adverse_media import agent
from app.common import service

service.serve("adverse_media", agent.PORT, agent.SKILLS, agent.handle)
