"""The only file that talks to an AI engine. Swap the engine by rewriting ask()."""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
from pathlib import Path

from pydantic import BaseModel, ValidationError

from . import config

MESSAGES = {
    "missing": "Claude Code is not installed. Install it from https://claude.com/claude-code, "
               "run `claude` once to log in, then search again.",
    "logged_out": "Claude Code is logged out. Open a terminal, run `claude`, log in, then press Resume.",
    "limit": "Your Claude plan has reached its usage limit. Wait until it resets, then press Resume. "
             "Everything found so far is kept.",
    "offline": "The internet connection is not working. Check it, then press Resume. "
               "Nothing new was looked up while it was down.",
    "stopped": "Stopped by you.",
    "timeout": "One AI call took too long and was ended.",
    "budget": "One AI call reached its own spending cap.",
    "bad_output": "One AI call did not return a usable answer.",
    "no_search": "One search call answered without searching the web, so its answer was thrown away.",
}
FINAL = {"missing", "logged_out", "limit", "offline", "stopped"}  # no retry; the whole run must pause

stopping = threading.Event()
usage = {"calls": 0, "failed": 0, "searches": 0, "cost_usd": 0.0}
_procs: set[subprocess.Popen] = set()
_lock = threading.Lock()


class AskError(Exception):
    def __init__(self, kind: str, detail: str = ""):
        super().__init__(MESSAGES[kind])
        self.kind, self.detail = kind, detail[:500]

    @property
    def final(self) -> bool:
        return self.kind in FINAL


def ask(prompt: str, schema: type[BaseModel], web: bool = False) -> BaseModel:
    """Send one prompt and get back a validated `schema` object. Retries once, then raises AskError."""
    try:
        return _once(prompt, schema, web)
    except AskError as error:
        if error.final:
            raise
        if not online():  # the CLI may only say "timeout" when the network is gone
            raise AskError("offline")
        return _once(prompt, schema, web)


def online() -> bool:
    try:
        socket.create_connection(("api.anthropic.com", 443), timeout=5).close()
        return True
    except OSError:
        return False


def reset() -> None:
    stopping.clear()
    with _lock:
        usage.update(calls=0, failed=0, searches=0, cost_usd=0.0)


def stop() -> None:
    """End every running child process. New calls fail until reset()."""
    stopping.set()
    with _lock:
        running = list(_procs)
    for proc in running:
        _kill(proc)


def _command() -> list[str]:
    path = shutil.which("claude")
    if not path:
        raise AskError("missing")
    if path.lower().endswith((".cmd", ".bat", ".ps1")):
        # A batch shim would re-parse the JSON schema as shell text, so call the real program behind it.
        package = Path(path).parent / "node_modules" / "@anthropic-ai" / "claude-code"
        if (package / "bin" / "claude.exe").exists():
            return [str(package / "bin" / "claude.exe")]
        if (package / "cli.js").exists() and shutil.which("node"):
            return [shutil.which("node"), str(package / "cli.js")]
        raise AskError("missing", "only a batch shim was found")
    return [path]


def _env() -> dict:
    """Drop variables that would switch the login, e.g. an API key or an enclosing Claude session."""
    keep = {"CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_GIT_BASH_PATH"}
    return {k: v for k, v in os.environ.items()
            if k.upper() in keep or not k.upper().startswith(("CLAUDE", "ANTHROPIC"))}


def _kill(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        proc.kill()


def _once(prompt: str, schema: type[BaseModel], web: bool) -> BaseModel:
    if stopping.is_set():
        raise AskError("stopped")
    tools = "WebSearch" if web else ""
    command = _command() + [
        "-p", "--output-format", "json", "--json-schema", json.dumps(schema.model_json_schema()),
        "--safe-mode", "--no-session-persistence", "--permission-mode", "dontAsk",
        "--max-budget-usd", str(config.CALL_BUDGET_USD),
        "--model", config.MODEL_WEB if web else config.MODEL_READ, "--tools", tools]
    if web:
        command += ["--allowedTools", "WebSearch"]
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}

    with _lock:
        usage["calls"] += 1
    try:
        with tempfile.TemporaryDirectory(prefix="fullride-", ignore_cleanup_errors=True) as empty:
            try:
                proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, cwd=empty, env=_env(), shell=False, **options)
            except OSError as error:
                raise AskError("missing", str(error))
            with _lock:
                _procs.add(proc)
            try:
                if stopping.is_set():  # Stop was pressed while the process was starting
                    _kill(proc)
                out, err = proc.communicate(prompt.encode("utf-8"), timeout=config.CALL_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                _kill(proc)
                proc.communicate()
                raise AskError("timeout")
            finally:
                with _lock:
                    _procs.discard(proc)
        if stopping.is_set():
            raise AskError("stopped")
        return _read(out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), proc.returncode, schema, web)
    except AskError as error:
        with _lock:
            usage["failed"] += error.kind != "stopped"
        raise


def _read(out: str, err: str, code: int, schema: type[BaseModel], web: bool) -> BaseModel:
    try:
        reply = json.loads(out)
        assert isinstance(reply, dict)
    except (ValueError, AssertionError):
        raise AskError(_kind(out + err, None), out[-300:] + err[-300:])
    searches = sum(m.get("webSearchRequests") or 0 for m in (reply.get("modelUsage") or {}).values())
    with _lock:
        usage["cost_usd"] += reply.get("total_cost_usd") or 0
        usage["searches"] += searches
    answer = reply.get("structured_output")
    if reply.get("is_error") or code != 0 or answer is None:
        text = f"{reply.get('subtype')} {reply.get('result')} {err}"
        raise AskError(_kind(text, reply.get("api_error_status")), text)
    if web and not searches:
        raise AskError("no_search")
    try:
        return schema.model_validate(answer)
    except ValidationError as error:
        raise AskError("bad_output", str(error))


def _kind(text: str, status: int | None) -> str:
    low = text.lower()
    if status == 401 or re.search(r"/login|not logged in|invalid api key|oauth token|authentication", low):
        return "logged_out"
    if status == 429 or re.search(r"(usage|session|weekly|hour|rate) limit|hit your limit|limit reached", low):
        return "limit"
    if re.search(r"enotfound|econnrefused|econnreset|etimedout|eai_again|unable to connect|fetch failed|"
                 r"connection error|network error", low):
        return "offline"
    if "max_budget" in low:
        return "budget"
    return "bad_output"
