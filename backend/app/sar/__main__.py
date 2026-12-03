from app.common.service import run
from app.sar.server import PORT, app

run(app, PORT)
