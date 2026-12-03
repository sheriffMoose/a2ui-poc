from aml.common import service
from aml.kyc import agent

service.serve("kyc", agent.PORT, agent.SKILLS, agent.handle)
