"""Live evaluation: does a search that starts from nothing find schemes we know exist?

Run by hand: python -m evals.run            a new Deep search (uses your Claude plan)
             python -m evals.run --quick    a new Quick search
             python -m evals.run --resume   finish the last evaluation if it stopped early
             python -m evals.run --report   only print the last evaluation again
The app never reads this folder.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("FULLRIDE_EVAL_DATA", HERE / "last_run"))
os.environ["FULLRIDE_DATA"] = str(WORK)  # set before the app is imported, so the user's own database is never touched

from fullride import db, pipeline  # noqa: E402
from fullride.profile import Profile  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    expected = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    if "--report" not in sys.argv:
        if "--resume" in sys.argv:
            run_id = db.row("SELECT max(id) AS id FROM runs")["id"]
        else:
            shutil.rmtree(WORK, ignore_errors=True)  # only this folder's own results: every evaluation starts from zero
            run_id = pipeline.create(Profile(**expected["profile"]), "quick" if "--quick" in sys.argv else "deep")
        print("Searching. This takes a while.", flush=True)
        pipeline.work(run_id)
    return report(db.row("SELECT max(id) AS id FROM runs")["id"], expected["items"])


def report(run_id: int, items: list[dict]) -> int:
    leads = db.rows("SELECT * FROM leads WHERE run_id = ?", run_id)
    for lead in leads:
        lead["result"] = db.loads(lead["result"])
    known, found, wrong = set(), 0, []
    print(f"{'Expected scheme':32} {'Found':6} {'Verdict':14} Judged as expected")
    for item in items:
        pattern = item.get("pattern") or "|".join(rf"(?<!\w){re.escape(a)}(?!\w)" for a in item["aliases"])
        hits = [lead for lead in leads if re.search(pattern, lead["name"], re.I)]
        known |= {lead["id"] for lead in hits}
        verdicts = {(lead["result"] or {}).get("verdict", "Couldn't read" if lead["error"] else "Not checked") for lead in hits}
        found += bool(hits) and item["group"] == "find"
        if "Match" in verdicts and "Match" not in item["expect"]:
            wrong.append(item["name"])
        judged = "-" if not hits else "yes" if verdicts & set(item["expect"]) else "no"
        print(f"{item['name']:32} {'yes' if hits else 'NO':6} {', '.join(sorted(verdicts)) or '-':14} {judged}")
    total = sum(item["group"] == "find" for item in items)
    others = [lead for lead in leads if lead["id"] not in known and (lead["result"] or {}).get("verdict") == "Match"]
    cover = pipeline.coverage(run_id)
    print(f"\nRecall: {found} of {total} ({found / total:.0%}). Target: 80%.")
    print(f"Wrong Matches among the known schemes: {len(wrong)} {wrong or ''}. Target: 0.")
    print(f"Other Matches to check by hand: {len(others)}")
    for lead in others:
        print(f"  {lead['name']}: {lead['url']}")
    print(f"Verdicts: {cover['verdicts']}, could not read: {cover['leads_unread']}, not checked: {cover['leads_waiting']}")
    print(f"Leads: {cover['leads']}, queries: {len(cover['queries'])}, pages read: {cover['pages_read']}, pages failed: {cover['pages_failed']}")
    print(f"Catalogue pages: {sum(c['pages'] for c in cover['catalogues'])}, usage: {cover['usage']}, minutes: {cover['minutes']}")
    print(f"Stopped because: {cover['why_stopped']}")
    return 0 if found / total >= 0.8 and not wrong else 1


if __name__ == "__main__":
    sys.exit(main())
