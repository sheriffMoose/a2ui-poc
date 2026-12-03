from app.aml.kyc import agent
from app.common import service

service.serve("kyc", agent.PORT, agent.SKILLS, agent.handle)
