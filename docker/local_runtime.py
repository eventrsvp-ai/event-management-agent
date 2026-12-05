"""Run API and Streamlit in one local container without exposing API port."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from urllib.request import urlopen


def healthy():
    try:
        with urlopen("http://127.0.0.1:8000/api/v1/health", timeout=2) as response:
            if json.load(response).get("status") != "ok":
                return False
        with urlopen("http://127.0.0.1:8501/_stcore/health", timeout=2) as response:
            return response.status == 200
    except (OSError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--health", action="store_true")
    args = parser.parse_args()
    if args.health:
        return 0 if healthy() else 1
    if os.environ.get("API_BASE_URL") != "http://127.0.0.1:8000":
        print("Local runtime requires the internal loopback API.", file=sys.stderr)
        return 2
    commands = [
        [sys.executable, "-m", "uvicorn", "app.api.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-access-log"],
        [sys.executable, "-m", "streamlit", "run", "app/main.py", "--server.address=0.0.0.0",
         "--server.port=8501", "--server.headless=true", "--browser.gatherUsageStats=false"],
    ]
    children = []
    stopping = False
    def stop(signum, frame):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        for command in commands:
            children.append(subprocess.Popen(command))
        while not stopping:
            if any(child.poll() is not None for child in children):
                return 1
            time.sleep(0.25)
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    raise SystemExit(main())
