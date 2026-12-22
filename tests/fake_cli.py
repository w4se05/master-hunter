"""Stands in for the real CLI. The first argument picks how it behaves."""
import json
import subprocess
import sys
import time
from pathlib import Path

mode, note = sys.argv[1], Path(sys.argv[2])
with note.open("a") as f:
    f.write("call\n")
good = {"subtype": "success", "is_error": False, "structured_output": {"answer": sys.stdin.buffer.read().decode()},
        "total_cost_usd": 0.01, "modelUsage": {"m": {"webSearchRequests": 1 if mode == "web" else 0}}}
if mode == "hang":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    note.with_suffix(".child").write_text(str(child.pid))
    time.sleep(60)
if mode == "not_json":
    print("Oops")
    sys.exit(0)
if mode == "is_error":
    good["is_error"] = True
if mode == "no_output":
    del good["structured_output"]
if mode == "wrong_shape":
    good["structured_output"] = {"other": 1}
if mode == "logged_out":
    good.update(is_error=True, result="Not logged in · Please run /login")
if mode == "limit":
    good.update(is_error=True, result="You've hit your limit · resets 5pm", api_error_status=429)
if mode == "offline":
    good.update(is_error=True, result="API Error: Unable to connect to API (ENOTFOUND)")
if mode == "flaky" and note.read_text().count("call") == 1:
    good["is_error"] = True
print(json.dumps(good))
sys.exit(3 if mode == "exit_code" else 0)
