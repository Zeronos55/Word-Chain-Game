"""Sets the game up the first time, then starts it and opens it in the browser.

Windows: double-click start-game.bat, which runs this file. Mac or Linux: python3 start_game.py
"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
REQUIREMENTS = BACKEND / "requirements.txt"
VENV = BACKEND / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
INSTALLED = VENV / "installed.txt"  # which requirements.txt the last finished setup used
PORTS = range(8000, 8010)
LONGEST_WINDOWS_FOLDER = 90  # characters; the longest installed file adds about 165 more
START_TIMEOUT = 300  # seconds; the first start is slow while antivirus scans the new files

# Talk to this computer directly, even if a proxy is configured.
local = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class StartError(Exception):
    """A problem to explain to the player."""


def venv_works() -> bool:
    """False if there is no .venv yet, or the Python it was made with has been removed."""
    try:
        check = [VENV_PYTHON, "-c", "import sys, pip; sys.exit(sys.version_info < (3, 10))"]
        return subprocess.run(check, capture_output=True).returncode == 0
    except OSError:
        return False


def set_up() -> None:
    wanted = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    works = venv_works()
    if works and INSTALLED.exists() and INSTALLED.read_text() == wanted:
        return

    print("Setting up the game. This happens once, needs internet and takes a few minutes.\n", flush=True)
    if not works and subprocess.run([sys.executable, "-m", "venv", "--clear", VENV]).returncode:
        raise StartError(f"Could not create {VENV}.\nClose any other game window, delete that folder and try again.")
    # --no-compile: compiled files have much longer names, which can pass Windows' 260 character limit on paths.
    pip = [VENV_PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--prefer-binary", "--no-compile",
           "-r", REQUIREMENTS]
    if subprocess.run(pip).returncode:
        advice = "Check your internet connection, then start the game again."
        if os.name == "nt" and len(str(ROOT)) > LONGEST_WINDOWS_FOLDER:
            advice = (f"The game's folder is probably nested too deep for Windows:\n  {ROOT}\n"
                      "Move it somewhere shorter, such as your Desktop, then start the game again.")
        raise StartError(f"Could not install what the game needs. The reason is in the lines above.\n{advice}")
    INSTALLED.write_text(wanted)
    print("\nSetup finished.\n")


def game_answers(port: int) -> bool:
    try:
        with local.open(f"http://127.0.0.1:{port}/health", timeout=2) as reply:
            return "brain" in json.load(reply)
    except (OSError, ValueError, TypeError):
        return False


def in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", port)) == 0:
            return True
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


def open_game(port: int) -> None:
    url = f"http://localhost:{port}"
    print(f"The game is at {url}\nIf no browser opens, copy that address into one.\n", flush=True)
    webbrowser.open(url)


def run_game(port: int) -> None:
    print("Starting the game...", flush=True)
    server = subprocess.Popen(
        [VENV_PYTHON, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"], cwd=BACKEND)
    try:
        give_up = time.monotonic() + START_TIMEOUT
        while not game_answers(port):
            if server.poll() is not None:
                raise StartError("The game stopped while starting. The reason is in the lines above.")
            if time.monotonic() > give_up:
                raise StartError("The game is taking too long to start. Please try again.")
            time.sleep(0.3)
        open_game(port)
        print("Keep this window open while you play. Close it to stop the game.", flush=True)
        if server.wait():
            raise StartError("The game stopped unexpectedly. The reason is in the lines above.")
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait()


def main() -> None:
    if sys.version_info < (3, 10):
        raise StartError("This game needs Python 3.10 or newer: https://www.python.org/downloads/")
    if game_answers(PORTS[0]):
        print("The game is already running in another window.")
        open_game(PORTS[0])
        time.sleep(3)  # long enough to read before the window closes
        return
    set_up()
    port = next((p for p in PORTS if not in_use(p)), None)
    if port is None:
        raise StartError(f"Ports {PORTS[0]} to {PORTS[-1]} are all in use. Close some programs and try again.")
    run_game(port)


if __name__ == "__main__":
    try:
        main()
    except StartError as problem:
        sys.exit(f"\n{problem}")
    except KeyboardInterrupt:
        print("\nGame stopped.")
