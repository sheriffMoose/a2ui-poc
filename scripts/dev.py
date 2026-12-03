"""Dev launcher for `make dev` / `make dev-agents` (stdlib only, Windows and macOS).

Starts the processes, and on Ctrl+C (or when any of them exits) kills every process tree:
`taskkill /T /F` on Windows, where Git Bash's `kill 0` misses native children (uv, node), and
the process group elsewhere.

    python scripts/dev.py dev          # main.py (PORT, default 8000) + Vite
    python scripts/dev.py dev-agents   # orchestrator, screening, kyc standalone + Vite
WEB_PORT (default 5180) moves Vite.
"""

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = sys.platform == "win32"
WEB_PORT = os.environ.get("WEB_PORT", "5180")


def commands(mode: str) -> list[tuple[str, list[str], dict]]:
    web = [shutil.which("npm") or "npm", "run", "dev", "--", "--port", WEB_PORT]
    if mode == "dev":
        return [("backend", ["uv", "run", "python", "main.py"], {}), ("frontend", web, {})]
    if mode == "dev-agents":
        agents = [
            # Each on its own port, whatever PORT the shell has.
            ("backend", ["uv", "run", "python", "-m", f"app.aml.{a}"], {"PORT": str(port)})
            for a, port in (("orchestrator", 10100), ("screening", 10101), ("kyc", 10102))
        ]
        return [*agents, ("frontend", web, {"VITE_ORCHESTRATOR_URL": "http://localhost:10100"})]
    sys.exit(f"usage: dev.py dev|dev-agents (got {mode!r})")


def kill(p: subprocess.Popen) -> None:
    if p.poll() is not None:
        return
    if WIN:
        subprocess.run(
            ["taskkill", "/pid", str(p.pid), "/T", "/F"], check=False, capture_output=True
        )
    else:
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def interrupt(*_):
    raise KeyboardInterrupt


def main() -> int:
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):  # SIGBREAK: Ctrl+Break on Windows
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupt)
    procs: list[subprocess.Popen] = []
    try:
        for cwd, argv, env in commands(sys.argv[1] if len(sys.argv) > 1 else ""):
            procs.append(
                subprocess.Popen(
                    argv,
                    cwd=ROOT / cwd,
                    env={**os.environ, **env},
                    # Own group: Ctrl+C reaches only this launcher, which then kills the trees.
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if WIN else 0,
                    start_new_session=not WIN,
                )
            )
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
        return next(p.returncode for p in procs if p.poll() is not None)
    except KeyboardInterrupt:
        return 0
    finally:
        for p in procs:
            kill(p)


if __name__ == "__main__":
    sys.exit(main())
