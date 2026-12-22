import os
import sys
import threading
import time
from pathlib import Path

import pytest
from pydantic import BaseModel

from fullride import ask, config


class Answer(BaseModel):
    answer: str


@pytest.fixture
def cli(tmp_path, monkeypatch):
    note = tmp_path / "calls.txt"

    def use(mode):
        monkeypatch.setattr(ask, "_command", lambda: [sys.executable, str(Path(__file__).with_name("fake_cli.py")), mode, str(note)])
        return lambda: note.read_text().count("call")
    return use


def alive(pid: int) -> bool:
    if os.name == "nt":
        import subprocess
        return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def test_prompt_goes_through_stdin_and_answer_is_validated(cli):
    cli("good")
    assert ask.ask("Tiếng Việt & \"quotes\" $(x)", Answer).answer == "Tiếng Việt & \"quotes\" $(x)"
    assert ask.usage["calls"] == 1 and ask.usage["cost_usd"] == 0.01


@pytest.mark.parametrize("mode, kind", [("is_error", "bad_output"), ("no_output", "bad_output"), ("wrong_shape", "bad_output"),
                                        ("exit_code", "bad_output"), ("not_json", "bad_output")])
def test_failures_are_retried_once_then_reported(cli, mode, kind):
    calls = cli(mode)
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == kind and calls() == 2 and ask.usage["failed"] == 2


@pytest.mark.parametrize("mode", ["logged_out", "limit", "offline"])
def test_problems_the_user_must_fix_are_not_retried(cli, mode):
    calls = cli(mode)
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == mode and error.value.final and calls() == 1


def test_network_lost_during_a_search_is_reported_as_offline(cli, monkeypatch):
    calls = cli("not_json")
    monkeypatch.setattr(ask, "online", lambda: False)
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == "offline" and calls() == 1


def test_one_retry_can_succeed(cli):
    calls = cli("flaky")
    assert ask.ask("x", Answer).answer == "x" and calls() == 2


def test_web_answer_without_a_search_is_thrown_away(cli):
    cli("good")
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer, web=True)
    assert error.value.kind == "no_search"
    cli("web")
    assert ask.ask("x", Answer, web=True).answer == "x"


def test_missing_cli(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(ask.shutil, "which", lambda name: None)
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == "missing" and "Install" in str(error.value)


def _wait_for(path):
    for _ in range(100):
        if path.exists() and path.read_text():
            return int(path.read_text())
        time.sleep(0.1)
    raise AssertionError("the fake CLI did not start")


def test_timeout_ends_the_process_tree(cli, tmp_path, monkeypatch):
    cli("hang")
    monkeypatch.setattr(config, "CALL_TIMEOUT_S", 2)
    with pytest.raises(ask.AskError) as error:
        ask._once("x", Answer, False)
    assert error.value.kind == "timeout" and not alive(_wait_for(tmp_path / "calls.child"))


def test_stop_leaves_no_child_process(cli, tmp_path):
    cli("hang")
    errors = []

    def call():
        try:
            ask.ask("x", Answer)
        except ask.AskError as error:
            errors.append(error.kind)
    thread = threading.Thread(target=call)
    thread.start()
    child = _wait_for(tmp_path / "calls.child")
    assert alive(child)
    ask.stop()
    thread.join(10)
    assert errors == ["stopped"] and not alive(child) and not ask._procs
