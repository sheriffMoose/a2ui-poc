import logging
import os

import uvicorn

from app.sar.server import PORT, app

logging.basicConfig(level=logging.INFO)
uvicorn.run(app, host=os.environ.get("HOST", "localhost"), port=PORT)
