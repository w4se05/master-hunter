"""Start Fullride with `python run.py`. The first start creates .venv and installs what the app needs."""
import importlib.util
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MODULES = ["fastapi", "uvicorn", "httpx", "pypdf", "selectolax"]


def main() -> int:
    if sys.version_info < (3, 11):
        print(f"Fullride needs Python 3.11 or newer. This is {sys.version.split()[0]}.")
        return 1
    if Path(sys.prefix).resolve() != VENV.resolve():
        return start_in_venv()
    if missing := [m for m in MODULES if not importlib.util.find_spec(m)]:
        print("Installing:", ", ".join(missing))
        pip = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check",
               "-r", str(ROOT / "requirements.txt")]
        if subprocess.call(pip):
            print("The install failed. Check your internet connection and run this again.")
            return 1
        importlib.invalidate_caches()
    try:
        importlib.import_module("selectolax.lexbor")
    except ImportError as error:
        print(f"A required component could not be loaded: {error}")
        print("On Windows this usually means the folder path is too long. Move Fullride somewhere shorter, "
              "such as C:\\Fullride, delete its .venv folder and run this again.")
        return 1
    if not shutil.which("claude"):
        print("Note: Claude Code was not found. The app will open, but searching needs it: "
              "https://claude.com/claude-code")
    return serve()


def start_in_venv() -> int:
    if not VENV_PYTHON.exists():
        print("First start: creating a private Python environment in .venv")
        if subprocess.call([sys.executable, "-m", "venv", str(VENV)]):
            print("Could not create .venv. On Debian or Ubuntu, install python3-venv first.")
            return 1
    try:
        return subprocess.call([str(VENV_PYTHON), str(ROOT / "run.py"), *sys.argv[1:]])
    except KeyboardInterrupt:
        return 0


def serve() -> int:
    import uvicorn

    from fullride import config
    url = f"http://127.0.0.1:{config.PORT}"
    print(f"Fullride is at {url}  (press Ctrl+C to quit)", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    # Live progress holds a connection open; do not let it block Ctrl+C.
    uvicorn.run("fullride.server:app", host="127.0.0.1", port=config.PORT, log_level="warning",
                timeout_graceful_shutdown=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
