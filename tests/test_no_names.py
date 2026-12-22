import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {"evals", ".venv", ".git", "data", "__pycache__", ".pytest_cache"}


def test_no_scholarship_name_appears_outside_evals():
    items = json.loads((ROOT / "evals/expected.json").read_text(encoding="utf-8"))["items"]
    names = {n for item in items for n in [item["name"], *item["aliases"]]}
    pattern = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, names)) + r")(?!\w)", re.I)
    files = [p for p in ROOT.rglob("*") if p.is_file() and not SKIP & set(p.relative_to(ROOT).parts)]
    assert len(files) > 15
    found = {str(p.relative_to(ROOT)): hits for p in files if (hits := pattern.findall(p.read_text("utf-8", "ignore")))}
    assert not found


def test_the_app_never_reads_the_evals_folder():
    for path in [ROOT / "run.py", *(ROOT / "fullride").rglob("*.py")]:
        assert "evals" not in path.read_text(encoding="utf-8"), path
