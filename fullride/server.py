"""The local web server. It answers only this computer, and only its own page may change data."""
import asyncio
import datetime as dt
import json
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ask, calendar_file, config, cv, db, net, pipeline, profile
from .profile import Profile

TOKEN = secrets.token_urlsafe(32)
STATIC = config.ROOT / "static"
HOSTS = {f"127.0.0.1:{config.PORT}", f"localhost:{config.PORT}"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


@asynccontextmanager
async def lifespan(_: FastAPI):
    pipeline.mark_interrupted()
    yield
    await asyncio.to_thread(pipeline.stop)  # closing the app ends every child process


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Host check stops DNS rebinding, Origin check stops other sites, the token stops everything else."""
    origin = request.headers.get("origin")
    if request.headers.get("host") not in HOSTS or (origin and origin.removeprefix("http://") not in HOSTS):
        return JSONResponse({"detail": "This app only answers its own page on this computer."}, 403)
    if request.method not in ("GET", "HEAD") and \
            not secrets.compare_digest(request.headers.get("x-session-token", "").encode(), TOKEN.encode()):
        return JSONResponse({"detail": "This page is out of date. Reload it and try again."}, 403)
    response = await call_next(request)
    response.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                             "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
    return response


@app.get("/")
def index() -> HTMLResponse:
    return HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8").replace("{{token}}", TOKEN))


app.mount("/static", StaticFiles(directory=STATIC), name="static")


# ---------- profile and overview ----------

@app.get("/api/state")
def state() -> dict:
    saved = profile.load()
    return {"profile": saved and saved.model_dump(mode="json"), "modes": config.MODES, "angles": config.ANGLES,
            "ai": {"name": ask.name(), "claude": not config.AI_URL, "problem": ask.problem()}, "today": dt.date.today().isoformat(),
            "runs": db.rows("SELECT id, mode, started, finished, status, stop_reason FROM runs ORDER BY id DESC LIMIT 20")}


@app.put("/api/profile")
def save_profile(new: Profile) -> dict:
    profile.save(new)
    return {"saved": True}


@app.post("/api/cv/text")
async def cv_text(request: Request) -> dict:
    """Read the file on this computer only. The user sees this text before anything is sent to the AI."""
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > config.CV_MAX_BYTES:
            raise HTTPException(413, "This file is larger than 5 MB.")
    try:
        text = await asyncio.to_thread(cv.text_of, body)
    except net.FetchError as error:
        raise HTTPException(400, str(error))
    except UnicodeDecodeError:
        raise HTTPException(400, "This is not a PDF or a text file. Save your CV as a PDF, or paste its text.")
    if len(text) < 100:
        raise HTTPException(400, "This file has almost no readable text. It may be a scan. Paste the text instead.")
    return {"text": text}


class CvText(BaseModel):
    text: str = Field(min_length=100, max_length=4 * config.CV_MAX_CHARS)


@app.post("/api/cv/read")
def cv_read(body: CvText) -> dict:
    if pipeline.active():
        raise HTTPException(409, "Wait until the search has finished, then read your CV.")
    ask.reset()
    try:
        return cv.suggest(body.text)
    except ask.AskError as error:
        raise HTTPException(502, str(error))


# ---------- searching ----------

class NewRun(BaseModel):
    mode: Literal["quick", "deep"]


def _start(run_id: int) -> dict:
    if not pipeline.start(run_id):
        raise HTTPException(409, "A search is already running.")
    return {"id": run_id}


@app.post("/api/runs")
def new_run(body: NewRun) -> dict:
    person = profile.load()
    if not person:
        raise HTTPException(400, "Fill in your graduation date and fields of study first.")
    if pipeline.active():
        raise HTTPException(409, "A search is already running.")
    return _start(pipeline.create(person, body.mode))


def _run(run_id: int) -> dict:
    return db.row("SELECT id, mode, started, finished, status, stage, stop_reason FROM runs WHERE id = ?", run_id) \
        or _missing("search")


def _missing(what: str):
    raise HTTPException(404, f"This {what} was not found.")


@app.post("/api/runs/{run_id}/resume")
def resume_run(run_id: int) -> dict:
    if _run(run_id)["status"] == "done":
        raise HTTPException(409, "This search is already finished.")
    return _start(run_id)


@app.post("/api/runs/{run_id}/stop")
def stop_run(run_id: int) -> dict:
    if _run(run_id)["status"] == "running":
        pipeline.stop()
    return _run(run_id)


@app.get("/api/runs/{run_id}")
def show_run(run_id: int) -> dict:
    run = _run(run_id)
    before = db.row("SELECT id, started FROM runs WHERE id < ? AND status = 'done' ORDER BY id DESC LIMIT 1", run_id)
    now, earlier = _results(run_id), _results(before["id"]) if before else []
    old = {item["key"]: item for item in earlier}
    for item in now:
        was = old.pop(item["key"], None)
        if before and item["verdict"]:
            item["change"] = "New" if not was or not was["verdict"] else \
                f"Changed, was {was['verdict']}" if was["verdict"] != item["verdict"] else \
                "Changed date" if (was["round"] or {}).get("deadline") != (item["round"] or {}).get("deadline") else None
    gone = [item["name"] for item in old.values() if item["verdict"]]
    return {"run": run, "results": now, "coverage": pipeline.coverage(run_id), "previous": before,
            "not_found_this_time": gone}


def _results(run_id: int) -> list[dict]:
    """Best personal fit first, then the firmest verdict, then the nearest date. What you cannot enter comes last.

    A scholarship that covers many programmes counts as its best programme.
    """
    order = {"Match": 0, "Check": 1, "Later": 2, "No": 3, None: 4}
    fits = {"strong": 0, "good": 1, "open": 2, "unclear": 3, None: 3, "weak": 4}
    items = []
    for lead in db.rows("SELECT id, key, name, funder, country, url, stage, error, result FROM leads WHERE run_id = ?", run_id):
        result = db.loads(lead.pop("result"))
        lead["round"] = result and _fresh(result["round"])
        lead |= {name: result and result[name] for name in ("verdict", "why", "money", "warnings", "old_intake")}
        lead["fit"] = result and result.get("fit")  # results saved by an older version have none
        lead["programmes"] = [{key: p[key] for key in ("name", "university", "level")} for p in (result or {}).get("programmes", [])]
        items.append(lead)

    def place(i: dict) -> tuple:
        best = min(fits[f.get("level")] for f in [i["fit"] or {}, *i["programmes"]])
        return order[i["verdict"]] > 2, best, order[i["verdict"]], (i["round"] or {}).get("deadline") or "9999", i["name"]
    return sorted(items, key=place)


def _fresh(r: dict | None) -> dict | None:
    """Days left are counted from today, not from the day of the search."""
    return r and {**r, "days_left": (dt.date.fromisoformat(r["deadline"]) - dt.date.today()).days}


@app.get("/api/runs/{run_id}/events")
async def events(run_id: int, request: Request) -> StreamingResponse:
    last = int(request.headers.get("last-event-id") or request.query_params.get("after") or 0)

    async def stream():
        seen = last
        while True:
            for event in await asyncio.to_thread(db.rows, "SELECT id, at, text FROM events WHERE run_id = ? AND id > ? "
                                                 "ORDER BY id", run_id, seen):
                seen = event["id"]
                yield f"id: {seen}\ndata: {json.dumps(event)}\n\n"
            run = await asyncio.to_thread(db.row, "SELECT status FROM runs WHERE id = ?", run_id)
            if not run or run["status"] != "running":
                yield f"event: end\ndata: {json.dumps(run)}\n\n"
                return
            yield ": still here\n\n"
            await asyncio.sleep(0.7)
    return StreamingResponse(stream(), media_type="text/event-stream")


# ---------- one scholarship ----------

@app.get("/api/leads/{lead_id}")
def show_lead(lead_id: int) -> dict:
    lead = db.row("SELECT id, run_id, key, name, funder, country, url, found_on, error, result FROM leads WHERE id = ?",
                  lead_id) or _missing("scholarship")
    result = db.loads(lead.pop("result"))
    if result:
        result["round"] = _fresh(result["round"])
    pages = db.rows("SELECT url, title, fetched, error FROM pages WHERE lead_id = ? ORDER BY id", lead_id)
    tracked = db.row("SELECT key FROM tracked WHERE key = ?", lead["key"])
    return {**lead, "result": result, "pages": pages, "tracked": bool(tracked)}


@app.post("/api/leads/{lead_id}/recheck")
def recheck(lead_id: int) -> dict:
    if not db.row("SELECT id FROM leads WHERE id = ?", lead_id):
        _missing("scholarship")
    if pipeline.active():
        raise HTTPException(409, "Wait until the search has finished, then check this one again.")
    if message := pipeline.recheck(lead_id):
        raise HTTPException(502, message)
    return show_lead(lead_id)


# ---------- tracked ----------

STATUSES = ("Interested", "Preparing", "Applied", "Accepted", "Rejected")


class Tracked(BaseModel):
    status: Literal[STATUSES] = "Interested"
    next_action: str = Field(default="", max_length=300)
    date: dt.date | None = None
    notes: str = Field(default="", max_length=5000)


@app.get("/api/tracked")
def list_tracked() -> dict:
    return {"items": db.rows("SELECT * FROM tracked ORDER BY date IS NULL, date, name"), "statuses": STATUSES}


@app.post("/api/leads/{lead_id}/track")
def track(lead_id: int) -> dict:
    lead = show_lead(lead_id)
    r = (lead["result"] or {}).get("round") or {}
    db.execute("INSERT OR IGNORE INTO tracked VALUES (?, ?, ?, ?, ?, 'Interested', ?, ?, ?, '')", lead["key"], lead_id,
               lead["name"], lead["url"], lead["country"], (lead["result"] or {}).get("next", "Read the official page."),
               r.get("deadline"), int(r.get("projected", False)))
    return {"tracked": True}


@app.put("/api/tracked/{key}")
def update_tracked(key: str, new: Tracked) -> dict:
    old = db.row("SELECT date, projected FROM tracked WHERE key = ?", key) or _missing("tracked item")
    day = new.date and new.date.isoformat()
    projected = old["projected"] if day == old["date"] else 0  # a date the user typed is their own
    db.execute("UPDATE tracked SET status = ?, next_action = ?, date = ?, projected = ?, notes = ? WHERE key = ?",
               new.status, new.next_action, day, projected, new.notes, key)
    return {"saved": True}


@app.delete("/api/tracked/{key}")
def delete_tracked(key: str) -> dict:
    db.execute("DELETE FROM tracked WHERE key = ?", key)
    return {"deleted": True}


@app.get("/api/calendar.ics")
def calendar() -> Response:
    items = db.rows("SELECT * FROM tracked WHERE date IS NOT NULL ORDER BY date")
    return Response(calendar_file.build(items), media_type="text/calendar",
                    headers={"Content-Disposition": 'attachment; filename="fullride.ics"'})
