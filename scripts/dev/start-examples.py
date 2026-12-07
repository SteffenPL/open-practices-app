#!/usr/bin/env python3
"""Start Vite and a local API with disposable empty state."""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def choose_api_port() -> int:
    configured = os.environ.get("VITE_API_PORT")
    if configured:
        return int(configured)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--editor", action="store_true", help="Open the signed-in editor preview")
    options = parser.parse_args()
    npm = shutil.which("npm")
    if not npm:
        print("npm is required to run the Vite development server.", file=sys.stderr)
        return 1
    api_port = choose_api_port()
    env = os.environ.copy()
    env["HOST"] = "127.0.0.1"
    env["PORT"] = str(api_port)
    env["VITE_API_PORT"] = str(api_port)
    with tempfile.TemporaryDirectory(prefix="open-practices-examples-") as temporary_data:
        env["OPEN_PRACTICES_DB"] = str(Path(temporary_data) / "examples.sqlite")
        frontend = ["node", "scripts/dev/open-editor.mjs"] if options.editor else [npm, "run", "dev", "--", "--host", "127.0.0.1"]
        return run_servers(env, api_port, sys.executable, frontend)


def run_servers(env: dict[str, str], api_port: int, python: str, frontend: list[str]) -> int:
    def handle_sigterm(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, handle_sigterm)
    api = subprocess.Popen([python, "-m", "server.server"], cwd=ROOT, env=env, start_new_session=True)
    vite = None
    try:
        for _ in range(50):
            if api.poll() is not None:
                raise RuntimeError("The local example API failed to start.")
            try:
                with socket.create_connection(("127.0.0.1", api_port), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("The local example API did not become ready.")
        vite = subprocess.Popen(
            frontend,
            cwd=ROOT, env=env, start_new_session=True,
        )
        print("The development API uses disposable empty state; no imported database is needed.")
        print("Open the Vite URL shown above. Stop both local servers with Ctrl+C.", flush=True)
        return vite.wait()
    except KeyboardInterrupt:
        return 0
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        if vite is not None:
            stop(vite)
        stop(api)


def stop(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, 0)
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    if process.poll() is None:
        process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
