import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

BACKEND = Path(__file__).resolve().parents[1]


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="session")
def mock_bitbucket():
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "mock_bitbucket.server:app", "--port", str(port), "--log-level", "warning"],
        cwd=BACKEND,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            httpx.get(base + "/rest/api/latest/application-properties", timeout=0.5)
            break
        except httpx.HTTPError:
            time.sleep(0.1)
    yield base
    proc.terminate()
