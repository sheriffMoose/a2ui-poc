"""Single-process dev server: every agent's FastAPI app mounted under one port (default 8000).

Each sub-app keeps its own card at `<prefix>/.well-known/agent-card.json` and JSON-RPC at
`<prefix>/`. The orchestrator still calls the specialists over A2A HTTP, on this same server.
Standalone (`python -m app.sar`, `python -m app.aml.<agent>`) still runs one agent per port.
Under uvicorn directly: `uvicorn --factory main:create` (no module-level app: importing main must
not change the orchestrator's allowlist).
"""

import os

from fastapi import FastAPI

from app.aml.adverse_media import agent as adverse_media
from app.aml.kyc import agent as kyc
from app.aml.orchestrator import agent as orchestrator
from app.aml.orchestrator import client
from app.aml.screening import agent as screening
from app.common import service
from app.sar import server as sar

PORT = int(os.environ.get("PORT", "8000"))
BASE = f"http://localhost:{PORT}"
SPECIALISTS = ["screening", "kyc", "adverse_media"]


def cards(base: str) -> dict[str, str]:
    """The orchestrator's allowlist in single mode: the specialists mounted on this server."""
    return {n: f"{base}/aml/{n}/.well-known/agent-card.json" for n in SPECIALISTS}


def specialist(name, module):
    return lambda **kw: service.build(name, module.PORT, module.SKILLS, module.handle, **kw)


# prefix -> builder(base_url=..., cors=...)
AGENTS = {
    "/sar": sar.build,
    "/aml/orchestrator": orchestrator.app,
    "/aml/screening": specialist("screening", screening),
    "/aml/kyc": specialist("kyc", kyc),
    "/aml/adverse_media": specialist("adverse_media", adverse_media),
}


def create(base: str = BASE) -> FastAPI:
    if not os.environ.get("AGENT_CARDS"):  # an explicit AGENT_CARDS still wins
        client.ALLOWLIST = cards(base)
    app = FastAPI(title="A2UI POC (all agents)")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "agents": list(AGENTS)}

    for prefix, build in AGENTS.items():
        # CORS is set once below: middleware on a mounted sub-app would duplicate the headers.
        app.mount(prefix, build(base_url=f"{base}{prefix}/", cors=False))
    service.add_cors(app)
    return app


if __name__ == "__main__":
    service.run(create(), PORT)
