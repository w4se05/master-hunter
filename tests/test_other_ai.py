"""Any AI that speaks the OpenAI chat format, played here by a small local server."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel

from fullride import ask, config, db, pipeline
from fullride.profile import Profile


class Answer(BaseModel):
    answer: str


@pytest.fixture
def ai(monkeypatch):
    """`ai.replies` maps a schema name to what the AI says. `ai.seen` holds every request."""
    class Service(BaseHTTPRequestHandler):
        def _send(self, status, data, headers=()):
            self.send_response(status)
            for pair in headers:
                self.send_header(*pair)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_GET(self):  # the web search
            server.seen.append(self.path)
            self._send(server.search_status, {"results": [{"title": "Found", "url": "https://uni.example/ma", "content": "A master's"}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            server.seen.append({**body, "key": self.headers.get("Authorization")})
            time.sleep(server.delay)
            if server.statuses:
                status = server.statuses.pop(0)
                if status != 200:
                    return self._send(status, {"error": server.error}, [("Retry-After", "0")])
            if server.no_schema and "response_format" in body:
                return self._send(400, {"error": "unknown field response_format"})
            text = body["messages"][0]["content"]
            said = '{"queries": ["funded history master"]}' if "Only write the search queries" in text else server.says
            self._send(200, {"choices": [{"message": {"content": said}}], **server.usage})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    server.seen, server.statuses, server.no_schema, server.search_status, server.delay = [], [], False, 200, 0
    server.error = "no"
    server.says, server.usage = '{"answer": "yes"}', {"usage": {"total_tokens": 50}}
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    for name, value in {"AI_URL": base, "AI_MODEL": "tiny", "AI_KEY": "test-key", "SEARCH_URL": base}.items():
        monkeypatch.setattr(config, name, value)
    monkeypatch.setattr(ask, "_plain_json", set())
    yield server
    server.shutdown()
    server.server_close()


def test_the_answer_is_checked_and_tokens_are_counted(ai):
    assert ask.ask("Tiếng Việt?", Answer).answer == "yes"
    sent = ai.seen[0]
    assert sent["model"] == "tiny" and sent["key"] == "Bearer test-key" and "Tiếng Việt?" in sent["messages"][0]["content"]
    assert ask.usage["tokens"] == 50 and ask.usage["calls"] == 1


@pytest.mark.parametrize("said", ['```json\n{"answer": "yes"}\n```', '<think>{maybe}</think>{"answer": "yes"}', 'Sure! {"answer": "yes"}'])
def test_text_around_the_answer_is_ignored(ai, said):
    ai.says, ai.usage = said, {}
    assert ask.ask("x", Answer).answer == "yes" and ask.usage["tokens"] > 0


def test_a_service_without_schemas_still_works(ai):
    ai.no_schema = True
    ask.ask("x", Answer), ask.ask("x", Answer)
    assert ["response_format" in r for r in ai.seen] == [True, False, False]


@pytest.mark.parametrize("status, kind", [(401, "logged_out"), (402, "limit"), (404, "not_found")])
def test_problems_the_user_must_fix_stop_at_once(ai, status, kind):
    ai.statuses = [status]
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == kind and error.value.final and len(ai.seen) == 1 and "Claude" not in str(error.value)


def test_a_wrong_key_reported_as_a_bad_request(ai):
    ai.statuses, ai.error = [400, 400], "Please pass a valid API key"
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == "logged_out"


def test_too_many_calls_waits_and_tries_again(ai):
    ai.statuses = [429, 429, 200]
    assert ask.ask("x", Answer).answer == "yes"
    ai.statuses = [429] * 9
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == "limit"


def test_a_wrong_answer_is_retried_once(ai):
    ai.says = '{"other": 1}'
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == "bad_output" and len(ai.seen) == 2


def test_web_calls_get_real_search_results(ai):
    assert ask.ask("Find a master's", Answer, web=True).answer == "yes"
    assert ai.seen[1].startswith("/search?q=funded+history+master") or "funded%20history" in ai.seen[1]
    last = ai.seen[2]["messages"][0]["content"]
    assert "https://uni.example/ma" in last and "Find a master's" in last and ask.usage["searches"] == 1


def test_a_broken_search_service_is_named(ai):
    ai.search_status = 403
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer, web=True)
    assert error.value.kind == "search" and error.value.final


def test_stop_does_not_wait_for_the_service(ai):
    ai.delay = 5
    threading.Timer(0.5, ask.stop).start()
    began = time.monotonic()
    with pytest.raises(ask.AskError) as error:
        ask.ask("x", Answer)
    assert error.value.kind == "stopped" and time.monotonic() - began < 3


@pytest.mark.parametrize("change, words", [
    ({"AI_MODEL": ""}, "FULLRIDE_AI_MODEL"), ({"SEARCH_URL": ""}, "web search"), ({"AI_URL": "api.example"}, "https://"),
    ({"AI_URL": "http://ai.example/v1"}, "unprotected"), ({"AI_URL": "https://ai.example/v1"}, None)])
def test_missing_settings_are_explained(ai, monkeypatch, change, words):
    for name, value in change.items():
        monkeypatch.setattr(config, name, value)
    assert words in ask.problem() if words else ask.problem() is None


def test_the_token_cap_ends_a_search(ai):
    person = Profile(graduation_date="2029-06-30", fields=["history"])
    run = pipeline.Run(pipeline.create(person, "quick"))
    run.check_budget()
    ask.usage["tokens"] = config.MODES["quick"]["tokens"]
    with pytest.raises(pipeline.OutOfBudget):
        run.check_budget()
    assert db.loads(db.row("SELECT state FROM runs")["state"])["usage"]["tokens"] == config.MODES["quick"]["tokens"]


def test_settings_file(tmp_path, monkeypatch):
    (tmp_path / "settings.txt").write_text('\ufeff# note=1\nFULLRIDE_AI_URL = https://a.example/v1?x=1\nFULLRIDE_AI_KEY="k"\nFULLRIDE_AI_MODEL=file\n',
                                           encoding="utf-8")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setenv("FULLRIDE_AI_MODEL", "environment")
    found = config._settings()
    assert found["FULLRIDE_AI_URL"] == "https://a.example/v1?x=1" and found["FULLRIDE_AI_KEY"] == "k"
    assert found["FULLRIDE_AI_MODEL"] == "environment" and "# note" not in found
