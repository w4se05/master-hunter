"""Runs the stages in order, saves after every step, and can be stopped, killed and resumed."""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

from . import ask as engine
from . import config, db, discover, extract, net
from .decide import Facts, decide, monthly
from .discover import Query, same_lead, trusted
from .profile import Profile
from .verify import check_claims, find_quote, looks_official, norm, numbers, plain, says_english

STAGES = ["plan", "discover", "sites", "read", "programmes", "done"]
ANGLE_CATALOGUE = 3
_thread: threading.Thread | None = None
_start_lock = threading.Lock()


class OutOfBudget(Exception):
    pass


def today() -> date:
    return date.today()


class Run:
    """One search. `state` is saved after each step, so a new process can carry on from it."""

    def __init__(self, run_id: int):
        row = db.row("SELECT * FROM runs WHERE id = ?", run_id)
        self.id, self.stage, self.mode = run_id, row["stage"], config.MODES[row["mode"]]
        self.profile = Profile.model_validate_json(row["profile"])
        self.about = self.profile.for_search()
        self.state = {"home": {}, "waiting": [], "used": [], "rounds": 0, "dry": 0, "new_this_round": 0,
                      "catalogues": [], "fit": {}, "topics": [], "costs": {}, "failures": [], "discovery_end": None,
                      "usage": {"calls": 0, "failed": 0, "searches": 0, "cost_usd": 0.0}, "seconds": 0.0,
                      **db.loads(row["state"], {})}
        self.before, self.seconds_before = {"tokens": 0, **self.state["usage"]}, self.state["seconds"]
        self.began, self.lock = time.monotonic(), threading.RLock()

    # ----- saving and reporting -----

    def save(self) -> None:
        with self.lock:
            self.state["usage"] = {k: round(self.before[k] + engine.usage[k], 4) for k in self.before}
            self.state["seconds"] = self.seconds_before + time.monotonic() - self.began
            db.execute("UPDATE runs SET state = ?, stage = ? WHERE id = ?", db.dumps(self.state), self.stage, self.id)

    def say(self, text: str) -> None:
        db.execute("INSERT INTO events (run_id, at, text) VALUES (?, ?, ?)", self.id, db.now(), text)

    def failure(self, text: str) -> None:
        with self.lock:
            self.state["failures"].append(text)
        self.say(text)

    def leads(self, where: str = "1") -> list[dict]:
        return db.rows(f"SELECT * FROM leads WHERE run_id = ? AND {where} ORDER BY id", self.id)

    def check_budget(self, share: float = 1.0) -> None:
        if engine.stopping.is_set():
            raise engine.AskError("stopped")
        self.save()
        if any(self.state["usage"][unit] >= self.mode[unit] * share for unit in ("cost_usd", "tokens")):
            raise OutOfBudget("the usage cap for this mode was reached")
        if self.state["seconds"] >= self.mode["minutes"] * 60 * share:
            raise OutOfBudget("the time cap for this mode was reached")

    def each(self, work, items: list, at_once: int, what: str) -> None:
        """Run work(item) in parallel. One failed item is noted; a problem that stops everything is raised."""
        with ThreadPoolExecutor(at_once) as pool:
            jobs = {pool.submit(work, item): item for item in items}
            try:
                for job in as_completed(jobs):
                    try:
                        job.result()
                    except engine.AskError as error:
                        if error.final:
                            raise
                        self.failure(f"{what} failed: {error}")
            except BaseException:
                pool.shutdown(wait=True, cancel_futures=True)
                raise

    # ----- the stages -----

    def go(self) -> str:
        end = "every lead there was room for was read"
        try:
            if self.stage == "plan":
                self.plan()
            if self.stage == "discover":
                self.discover()
            if self.stage == "sites":
                self.sites()
            if self.stage == "read":
                self.read()
            if self.stage == "programmes":
                self.programmes()
        except OutOfBudget as error:
            end = str(error)
            self.failure(f"Stopped early: {error}. Some leads were not checked.")
        self.save()
        return f"{self.state['discovery_end'] or 'the search ended early'}; {end}"

    def next(self, stage: str) -> None:
        self.stage = stage
        self.save()

    def plan(self) -> None:
        self.say("Planning where to look.")
        plan = discover.make_plan(self.about, today(), self.mode)
        self.state["topics"] = plan.specialisations[:4]
        self.state["home"] = plan.home.model_dump() if self.profile.nationality else {}
        self.state["waiting"] = [q.model_dump() for q in plan.queries if q.angle in self.mode["angles"]][:self.mode["queries"]]
        self.say(f"Planned {len(self.state['waiting'])} searches over {len(self.mode['angles'])} angles.")
        self.next("discover")

    def discover(self) -> None:
        try:
            while True:
                self.search_round()
                left = self.mode["queries"] - len(self.state["used"])
                if self.state["rounds"] >= self.mode["rounds"]:
                    self.state["discovery_end"] = f"the cap of {self.mode['rounds']} search rounds was reached"
                elif self.state["dry"] >= config.DRY_ROUNDS_TO_STOP:
                    self.state["discovery_end"] = f"two rounds in a row found fewer than {config.MIN_NEW_LEADS} new leads"
                elif left < 1:
                    self.state["discovery_end"] = f"the cap of {self.mode['queries']} searches was reached"
                if self.state["discovery_end"]:
                    break
                self.say("Looking at what is still missing and writing new searches.")
                leads = self.leads()
                per_angle: dict = {}
                for lead in leads:
                    per_angle[lead["angle"]] = per_angle.get(lead["angle"], 0) + 1
                more = discover.more_queries(self.about, today(), self.mode, [lead["name"] for lead in leads],
                                             per_angle, self.state["used"], min(24, left))
                used = {plain(q) for q in self.state["used"]}
                self.state["waiting"] = [q.model_dump() for q in more.queries
                                         if q.angle in self.mode["angles"] and plain(q.text) not in used][:left]
                self.save()
                if not self.state["waiting"]:
                    self.state["discovery_end"] = "no new searches were left to try"
                    break
        except OutOfBudget:
            self.state["discovery_end"] = "half of the budget was used for finding leads"
        except engine.AskError as error:
            if error.final:
                raise
            self.failure(f"Writing new searches failed: {error}")
            self.state["discovery_end"] = "new searches could not be written"
        self.say(f"Finished looking: {self.state['discovery_end']}.")
        self.next("sites")

    def search_round(self) -> None:
        waiting = [Query(**q) for q in self.state["waiting"]]
        by_angle: dict[int, list[Query]] = {}
        for query in waiting:
            by_angle.setdefault(query.angle, []).append(query)
        size = config.QUERIES_PER_CALL
        batches = [group[i:i + size] for group in by_angle.values() for i in range(0, len(group), size)]

        def work(batch: list[Query]) -> None:
            self.check_budget(0.5)
            self.say("Searching: " + " · ".join(q.text for q in batch))
            try:
                found = discover.search(batch, self.about, today()).leads
            except engine.AskError as error:
                if error.final:
                    raise
                self.finish_batch(batch, [])
                raise
            self.finish_batch(batch, [f.model_dump() for f in found])

        self.each(work, batches, config.SEARCH_CALLS_AT_ONCE, "One group of searches")
        self.read_catalogues()
        self.state["rounds"] += 1
        self.state["dry"] = self.state["dry"] + 1 if self.state["new_this_round"] < config.MIN_NEW_LEADS else 0
        self.say(f"Round {self.state['rounds']} found {self.state['new_this_round']} new leads, "
                 f"{len(self.leads())} in total.")
        self.state["new_this_round"] = 0
        self.save()

    def finish_batch(self, batch: list[Query], found: list[dict]) -> None:
        with self.lock:
            for lead in found:
                if lead["is_catalogue"] and self.add_catalogue(lead, batch[0].angle):
                    continue  # it becomes a lead itself only if no programmes come out of it
                self.add_lead(lead["name"], lead["funder"], lead["country"], lead["official_url"], lead["url_owner"],
                              batch[0].angle, lead["found_on"])
            texts = {q.text for q in batch}
            self.state["used"] += sorted(texts)
            self.state["waiting"] = [q for q in self.state["waiting"] if q["text"] not in texts]
            self.save()

    def add_lead(self, name, funder, country, url, owner, angle, found_on) -> bool:
        url = url if re.match(r"https?://", url or "") else None
        new = {"name": name.strip()[:200], "funder": (funder or "")[:200], "country": (country or "")[:120], "url": url,
               "owner": owner}
        if not new["name"]:
            return False
        with self.lock:
            for old in self.leads():
                if same_lead(new, old):
                    better = trusted(new) and (not trusted(old) or owner == "catalogue" != old["owner"])
                    if url and (not old["url"] or better) and old["stage"] == "found":
                        db.execute("UPDATE leads SET url = ?, owner = ? WHERE id = ?", url, owner, old["id"])
                    return False
            db.execute("INSERT INTO leads (run_id, key, name, funder, country, url, owner, angle, found_on) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", self.id, " ".join(sorted(discover.name_words(name))),
                       new["name"], new["funder"], new["country"], url, owner, angle, found_on)
            self.state["new_this_round"] += 1
            return True

    # ----- catalogues -----

    def add_catalogue(self, lead: dict, angle: int) -> bool:
        """Only a public body's or the funder's own catalogue is worth reading page by page."""
        url = lead["official_url"]
        if not url or not looks_official(url, lead["name"], lead["funder"]):
            return False
        if net.same_page(url) not in {net.same_page(c["url"]) for c in self.state["catalogues"]}:
            self.state["catalogues"].append({"url": url, "name": lead["name"], "funder": lead["funder"], "pages": 0, "entries": 0,
                                             "picked": 0, "end": None, "lead": lead, "angle": angle})
        return True

    def read_catalogues(self) -> None:
        for item in self.state["catalogues"]:
            left = self.mode["catalogue_pages"] - sum(c["pages"] for c in self.state["catalogues"])
            if item["end"] or left < 1:
                continue
            self.check_budget(0.5)
            self.say(f"Reading the catalogue at {net.site_of(item['url'])}, page by page.")
            try:
                entries, item["pages"], item["end"] = net.read_catalogue(item["url"], left)
                item["entries"] = len(entries)
                picks = discover.pick_programmes(entries, self.profile.fields, self.profile.background)
            except (net.FetchError, engine.AskError) as error:
                if isinstance(error, engine.AskError) and error.final:
                    item["end"] = None
                    raise
                item["end"] = f"failed: {error}"
                self.failure(f"The catalogue “{item['name']}” could not be read: {error}")
                picks = []
            if not picks:  # perhaps it is one scholarship after all
                lead = item["lead"]
                self.add_lead(lead["name"], lead["funder"], lead["country"], lead["official_url"], lead["url_owner"],
                              item["angle"], lead["found_on"])
            for pick in picks:
                item["picked"] += self.add_lead(pick["name"], item["funder"] or item["name"], "", pick["url"],
                                                "catalogue", ANGLE_CATALOGUE, item["url"])
            self.say(f"Read {item['pages']} catalogue pages and kept {item['picked']} new programmes in your fields.")
            self.save()

    # ----- official pages -----

    def chosen_leads(self) -> list[dict]:
        """The leads this mode has room for: best fit first, and equal fits take turns between angles."""
        listing_sites = discover.drop_aggregators(self.leads())
        excluded = [plain(c) for c in self.profile.excluded_countries]
        groups: dict[int, list] = {}
        for lead in self.leads():
            if lead["url"] and net.site_of(lead["url"]) in listing_sites and lead["owner"] != "aggregator":
                lead["owner"] = "aggregator"
                db.execute("UPDATE leads SET owner = 'aggregator' WHERE id = ?", lead["id"])
            if any(c and c in plain(lead["country"] or "") for c in excluded):
                continue
            groups.setdefault(lead["angle"], []).append(lead)
        for group in groups.values():
            group.sort(key=lambda lead: not trusted(lead))  # leads with a known official page first
        order = [group[i] for i in range(max(map(len, groups.values()), default=0))
                 for group in groups.values() if i < len(group)]
        fit = self.state["fit"]
        order.sort(key=lambda lead: -fit.get(str(lead["id"]), 2))  # a lead without a rating counts as "cannot tell"
        return order[:self.mode["leads"]]

    def rank(self) -> None:
        """Rate all leads against the profile. A batch that fails only loses its ratings."""
        leads = [lead for lead in self.leads() if str(lead["id"]) not in self.state["fit"]]
        self.say(f"Comparing {len(leads)} leads with your profile, to read the most promising first.")
        hours = self.profile.work_hours
        about = {**self.about, "work hours before graduation": "not given" if hours is None else hours}

        def work(batch: list[dict]) -> None:
            self.check_budget()
            ratings = discover.rate_fit(batch, about)
            with self.lock:
                self.state["fit"].update({str(k): v for k, v in ratings.items()})

        self.each(work, [leads[i:i + config.LEADS_PER_RANKING] for i in range(0, len(leads), config.LEADS_PER_RANKING)],
                  config.READ_CALLS_AT_ONCE, "Ranking some leads")

    def sites(self) -> None:
        if "chosen" not in self.state:
            self.rank()
            self.state["chosen"] = [lead["id"] for lead in self.chosen_leads()]
            self.save()
        need = [lead for lead in self.chosen_now() if lead["stage"] == "found" and not trusted(lead)]
        self.find_sites(need)
        self.next("read")

    def chosen_now(self) -> list[dict]:
        leads = {lead["id"]: lead for lead in self.leads()}
        return [leads[i] for i in self.state["chosen"] if i in leads]  # keeps the best first if a cap ends the run early

    def find_sites(self, leads: list[dict]) -> None:
        if not leads:
            return
        self.say(f"Finding the official pages of {len(leads)} leads.")

        def work(batch: list[dict]) -> None:
            self.check_budget(0.65)
            by_id = {lead["id"]: lead for lead in batch}
            for site in discover.find_sites(batch, today()).sites:
                lead = by_id.get(site.id)
                if lead and re.match(r"https?://", site.official_url or ""):
                    candidate = {**lead, "url": site.official_url, "owner": site.url_owner}
                    if trusted(candidate) or not trusted(lead) or lead["error"]:
                        db.execute("UPDATE leads SET url = ?, owner = ? WHERE id = ?", site.official_url, site.url_owner, lead["id"])
            for lead in batch:
                db.execute("UPDATE leads SET stage = 'sited' WHERE id = ?", lead["id"])

        try:
            self.each(work, [leads[i:i + 5] for i in range(0, len(leads), 5)], config.SEARCH_CALLS_AT_ONCE,
                      "Finding some official pages")
        except OutOfBudget:
            self.failure("The budget share for finding official pages was used up.")

    # ----- reading and judging -----

    def read(self) -> None:
        todo = [lead for lead in self.chosen_now() if lead["stage"] != "done"]
        self.say(f"Reading official pages for {len(todo)} leads.")
        retry: list[dict] = []

        def work(lead: dict) -> None:
            self.check_budget()
            if download(lead) and judge(self, lead):
                return
            if lead["stage"] in ("found", "fetched") and not lead.get("second_try"):
                retry.append(lead)
            else:
                could_not_read(lead)
                self.say(f"Couldn't read: {lead['name']}. {lead['error']}")

        self.each(work, todo, config.READ_CALLS_AT_ONCE, "Reading one scholarship")
        if retry:  # The address was wrong or closed to us. Look once for another official page.
            self.find_sites(retry)
            now = {lead["id"]: lead for lead in self.leads()}
            again = []
            for old in retry:
                if now[old["id"]]["url"] == old["url"]:
                    could_not_read(old)
                    self.say(f"Couldn't read: {old['name']}. {old['error']}")
                else:
                    again.append({**now[old["id"]], "stage": "sited", "second_try": True})
            self.each(work, again, config.READ_CALLS_AT_ONCE, "Reading one scholarship")
        self.next("programmes")

    def programmes(self) -> None:
        """Suggest programmes for scholarships that leave the choice to the user."""
        todo = [lead for lead in self.leads("result IS NOT NULL") if "programmes" not in (result := db.loads(lead["result"]))
                and (result.get("fit") or {}).get("level") == "open"]
        order = {"Match": 0, "Check": 1, "Later": 2}
        todo.sort(key=lambda lead: order[db.loads(lead["result"])["verdict"]])
        if todo := todo[:self.mode["schemes"]]:
            self.say(f"Looking for programmes that suit you inside {len(todo)} scholarships.")
        try:
            self.each(lambda lead: (self.check_budget(), suggest_programmes(self, lead)), todo, config.SEARCH_CALLS_AT_ONCE,
                      "Looking for programmes inside a scholarship")
        except OutOfBudget as error:
            self.failure(f"Programmes were not looked up for every scholarship: {error}.")
        self.next("done")


# ---------- one lead ----------

def download(lead: dict) -> bool:
    """Save the lead's official page and a few useful pages from the same site."""
    saved = db.rows("SELECT url FROM pages WHERE lead_id = ? AND error IS NULL", lead["id"])
    if saved and lead["stage"] == "fetched":
        return True
    db.execute("DELETE FROM pages WHERE lead_id = ?", lead["id"])
    if not lead["url"]:
        lead["error"] = "No official page was found."
        return False
    try:
        first = net.fetch(lead["url"])
    except net.FetchError as error:
        lead["error"] = str(error)
        _save_page(lead["id"], net.Page(lead["url"]), str(error))
        return False
    pages, tried = {first.hash: first}, {net.same_page(lead["url"]), net.same_page(first.url)}
    for wanted in [net.TOPICS] * config.EXTRA_PAGES_PER_LEAD + [net.CONTENT] * config.CONTENT_PAGES_PER_LEAD:
        if engine.stopping.is_set():
            raise engine.AskError("stopped")
        link = net.best_link(list(pages.values()), tried, discover.name_words(lead["name"]), wanted)
        if not link:
            continue
        tried.add(net.same_page(link.url))
        try:
            page = net.fetch(link.url)
            tried.add(net.same_page(page.url))
            pages.setdefault(page.hash, page)
        except net.FetchError as error:
            _save_page(lead["id"], net.Page(link.url), str(error))
    for page in pages.values():
        _save_page(lead["id"], page, None)
    lead["error"] = None
    db.execute("UPDATE leads SET stage = 'fetched', error = NULL WHERE id = ?", lead["id"])
    return True


def _save_page(lead_id: int, page: net.Page, error: str | None) -> None:
    db.execute("INSERT INTO pages (lead_id, url, fetched, hash, title, text, error) VALUES (?, ?, ?, ?, ?, ?, ?)",
               lead_id, page.url, db.now(), None if error else page.hash, page.title, page.text, error)


def could_not_read(lead: dict) -> None:
    db.execute("UPDATE leads SET stage = 'done', error = ?, result = NULL WHERE id = ?", lead["error"], lead["id"])


# Rules that rest on understanding a sentence. The others are sums done in Python, on facts we do not send out.
READ_RULES = {"level", "tuition", "living", "duration", "language", "other_language", "nationality", "field", "round"}


def judge(run, lead: dict) -> dict | None:
    """Extract, verify, decide, then read again: a No must be confirmed and a likely match must survive a disproof. Saves the result.

    Returns None, with lead["error"] set, if the pages do not describe this scholarship.
    """
    profile, home, now = run.profile, run.state["home"], today()
    pages = db.rows("SELECT url, title, text FROM pages WHERE lead_id = ? AND error IS NULL", lead["id"])
    try:
        found = extract.extract(lead, pages, profile.nationality, profile.fields, now)
    except engine.AskError as error:
        if not error.final:
            could_not_read({**lead, "error": f"The page was saved but could not be analysed. {error}"})
        raise
    if found.kind != "scholarship":
        lead["error"] = "The page lists many scholarships instead of describing this one." if found.kind == "list" \
            else "The page found is about something else."
        return None
    lead["country"] = tidy_countries(lead["country"]) or tidy_countries(found.country)
    # A lead taken from an official catalogue, or whose site passes both checks, is official on its own site.
    official = {net.site_of(p["url"]) for p in pages if trusted({**lead, "url": p["url"]})} if trusted(lead) else set()
    if official:
        official.add(net.site_of(lead["url"]))
    claims = check_claims([c.model_dump() for c in found.claims], pages, official)
    known = {c["field"] for c in claims if c["status"] == "ok"}
    more = extract.second_look(lead, pages, profile.nationality, profile.fields, now, known)
    claims += [c for c in check_claims([c.model_dump() for c in more], pages, official)
               if c["field"] not in known and c not in claims]
    pages = [{**p, "official": net.site_of(p["url"]) in official} for p in pages]
    cost = living_cost(run, lead, monthly(Facts(claims, now)))
    result = decide(lead, claims, profile, home, now, cost, pages=pages)
    doubts = {}
    work = next(r["evidence"] for r in result["rules"] if r["id"] == "work")
    if result["verdict"] == "Later" and work and work[0]["value"] != "none":  # some pages ask it of a few applicants only
        scope = extract.who_needs_work(lead, work, pages)
        if scope.applies_to == "some_applicants":
            doubts["work"] = scope.reason
            result = decide(lead, claims, profile, home, now, cost, pages=pages, doubts=doubts)
    if failed := [r for r in result["rules"] if r["status"] == "fail" and r["id"] in READ_RULES and r["evidence"]]:
        doubts |= {r.rule: r.reason for r in
                  extract.confirm_no(lead, failed, pages, profile.nationality, profile.fields, now).readings if not r.holds}
        result = decide(lead, claims, profile, home, now, cost, pages=pages, doubts=doubts)
    if result["verdict"] == "Match" or (result["verdict"] == "Check" and result["only_round_unknown"]):
        intake = result["round"] and result["round"]["intake"]
        problems = []
        silent = [r["label"] for r in result["rules"] if r["status"] == "pass" and not r["evidence"]]
        for p in extract.disprove(lead, pages, profile.nationality, intake, now, silent).problems:
            if page := find_quote(p.quote, pages, p.source_url):  # a disproof needs a real quote too
                problems.append({"quote": p.quote, "url": page["url"], "explanation": p.explanation, "official": True})
        result = decide(lead, claims, profile, home, now, cost, problems, pages=pages, doubts=doubts)
    result["fit"] = None
    if result["verdict"] != "No":
        try:
            result["fit"] = extract.personal_fit(lead, pages, profile.for_search())
        except engine.AskError as error:
            if error.final:
                raise
            run.failure(f"The personal fit of {lead['name']} could not be judged: {error}")
    result["checked"] = db.now()
    db.execute("UPDATE leads SET stage = 'done', error = NULL, country = ?, claims = ?, result = ? WHERE id = ?",
               lead["country"], db.dumps(claims), db.dumps(result), lead["id"])
    run.say(f"{result['verdict']}: {lead['name']}. {result['why']}")
    return result


def suggest_programmes(run, lead: dict) -> None:
    """Find programmes the user could choose with this scholarship, read their own pages, and keep the ones that fit."""
    kept, seen = [], set()
    for found in discover.find_programmes(lead, run.state["topics"] or run.profile.fields, today())[:config.PROGRAMMES_PER_SCHEME]:
        if not looks_official(found.url, found.university) or net.same_page(found.url) in seen:
            continue
        seen.add(net.same_page(found.url))
        pages = []
        try:
            pages.append(net.fetch(found.url))
            if link := net.best_link(pages, {net.same_page(found.url), net.same_page(pages[0].url)}, wanted=net.CONTENT):
                pages.append(net.fetch(link.url))
        except net.FetchError:
            if not pages:
                continue
        pages = [{"url": p.url, "title": p.title, "text": p.text, "official": True} for p in pages]
        fit = extract.personal_fit({"name": f"{found.name}, {found.university}"}, pages, run.profile.for_search(), extract.ProgrammeFit)
        if fit.pop("is_master") and fit["level"] in ("strong", "good"):
            page = find_quote(fit["english_quote"], pages) if says_english(fit["english_quote"]) else None
            english = page and {"quote": fit["english_quote"], "url": page["url"], "official": True}
            kept.append({**fit, "name": found.name, "university": found.university, "url": pages[0]["url"], "english": english})
    kept.sort(key=lambda p: (p["level"] != "strong", not p["english"]))
    result = db.loads(db.row("SELECT result FROM leads WHERE id = ?", lead["id"])["result"])
    db.execute("UPDATE leads SET result = ? WHERE id = ?", db.dumps({**result, "programmes": kept}), lead["id"])
    run.say(f"{lead['name']}: " + ("; ".join(f"{p['name']} ({p['university']})" for p in kept) or "no fitting programme found") + ".")


def tidy_countries(text: str | None) -> str:
    """'Chile (host: X); others not shown' becomes 'Chile'."""
    parts = re.split(r"[,;/&]|\band\b|\bor\b", re.sub(r"\([^)]*\)?", " ", text or ""))
    return ", ".join(dict.fromkeys(p for part in parts if (p := part.strip(" .")) and p[0].isupper() and len(p.split()) <= 4))


_cost_lock = threading.Lock()


def living_cost(run, lead: dict, stipend: tuple[float, str] | None) -> dict | None:
    """The official monthly living cost where the student would live, looked up live once per country and run."""
    country = (lead["country"] or "").split(",")[0]
    if not stipend or not country:
        return None
    key = f"{plain(country)} {stipend[1]}"
    with _cost_lock:
        costs = run.state["costs"]
        if key not in costs:
            run.say(f"Looking up official living costs in {country}.")
            costs[key] = _look_up_cost(country, stipend[1])
        return costs[key] or None


def _look_up_cost(country: str, currency: str) -> dict:
    try:
        url = extract.find_living_cost(country, currency).page_url
        if not url:
            return {}
        page = net.fetch(url)
        saved = {"url": page.url, "title": page.title, "text": page.text}
        figure = extract.read_living_cost(saved, country, currency)
    except net.FetchError:
        return {}
    except engine.AskError as error:
        if error.final:
            raise
        return {}
    if not figure.monthly_low or not find_quote(figure.quote, [saved]) or figure.monthly_low not in numbers(figure.quote):
        return {}
    return {"monthly": figure.monthly_low, "currency": currency, "quote": figure.quote, "url": page.url,
            "value": f"{currency} {figure.monthly_low:,.0f} a month", "official": looks_official(page.url)}


# ---------- start, stop, resume ----------

def active() -> bool:
    return bool(_thread and _thread.is_alive())


def create(profile: Profile, mode: str) -> int:
    return db.execute("INSERT INTO runs (mode, started, status, stage, profile, state) VALUES (?, ?, 'running', 'plan', ?, '{}')",
                      mode, db.now(), profile.model_dump_json())


def start(run_id: int) -> bool:
    """Work on a run in the background. Returns False if another run is active."""
    global _thread
    with _start_lock:
        if active():
            return False
        engine.reset()
        db.execute("UPDATE runs SET status = 'running', finished = NULL, stop_reason = NULL WHERE id = ?", run_id)
        _thread = threading.Thread(target=work, args=(run_id,), daemon=True)
        _thread.start()
        return True


def work(run_id: int) -> None:
    """Do the whole run in this thread and always leave a final status behind."""
    status, reason = "failed", "Something unexpected went wrong."
    run = None
    try:
        if not engine.online():
            raise engine.AskError("offline")
        run = Run(run_id)
        reason = run.go()
        status = "done"
    except engine.AskError as error:
        status, reason = "stopped" if error.kind == "stopped" else "failed", str(error)
    except Exception as error:
        reason = f"Something unexpected went wrong ({type(error).__name__}: {error})."
    finally:
        if run:
            run.save()
        db.execute("INSERT INTO events (run_id, at, text) VALUES (?, ?, ?)", run_id, db.now(),
                   "Search finished." if status == "done" else reason)
        db.execute("UPDATE runs SET status = ?, stop_reason = ?, finished = ? WHERE id = ?", status, reason, db.now(), run_id)


def stop() -> None:
    engine.stop()
    if _thread:
        _thread.join(timeout=config.FETCH_TIMEOUT_S + 10)


def mark_interrupted() -> None:
    """Runs that were active when the app was killed can be resumed."""
    db.execute("UPDATE runs SET status = 'interrupted', stop_reason = 'The app was closed during this search.' "
               "WHERE status = 'running'")


def recheck(lead_id: int) -> str | None:
    """Read one scholarship again, with today's profile. Returns an error message or None."""
    lead = db.row("SELECT * FROM leads WHERE id = ?", lead_id)
    if not engine.online():
        return engine.message("offline")
    engine.reset()
    row = db.row("SELECT * FROM runs WHERE id = ?", lead["run_id"])
    helper = Run(row["id"])
    helper.say = lambda text: None  # a finished run's progress log stays as it was
    helper.profile = Profile.model_validate_json(db.row("SELECT data FROM profile WHERE id = 1")["data"])
    lead["stage"] = "sited"
    helper.state["costs"] = {}
    try:
        if not download(lead):
            return f"Couldn't read the page: {lead['error']} The earlier result is kept."
        result = judge(helper, lead)
        if result and (result["fit"] or {}).get("level") == "open":
            suggest_programmes(helper, lead)
        return None if result else lead["error"]
    except engine.AskError as error:
        return f"{error} The earlier result is kept."


# ---------- coverage ----------

def coverage(run_id: int) -> dict:
    row = db.row("SELECT * FROM runs WHERE id = ?", run_id)
    state, mode = db.loads(row["state"], {}), config.MODES[row["mode"]]
    leads = db.rows("SELECT id, stage, error, result, angle FROM leads WHERE run_id = ?", run_id)
    pages = db.rows("SELECT error FROM pages WHERE lead_id IN (SELECT id FROM leads WHERE run_id = ?)", run_id)
    verdicts = {name: 0 for name in ("Match", "Check", "Later", "No")}
    for lead in leads:
        if lead["result"]:
            verdicts[db.loads(lead["result"])["verdict"]] += 1
    unread = sum(1 for lead in leads if lead["error"] and not lead["result"])
    waiting = sum(1 for lead in leads if lead["stage"] != "done")
    failures = state.get("failures", [])
    return {
        "angles": [{"name": config.ANGLES[n], "leads": sum(lead["angle"] == n for lead in leads)} for n in mode["angles"]],
        "angles_skipped": [name for n, name in config.ANGLES.items() if n not in mode["angles"]],
        "queries": state.get("used", []), "leads": len(leads), "pages_read": sum(not p["error"] for p in pages),
        "pages_failed": sum(bool(p["error"]) for p in pages), "leads_unread": unread, "leads_waiting": waiting,
        "catalogues": state.get("catalogues", []), "verdicts": verdicts, "usage": state.get("usage", {}),
        "minutes": round(state.get("seconds", 0) / 60, 1), "failures": failures, "why_stopped": row["stop_reason"],
        "incomplete": row["status"] != "done" or bool(failures or unread or waiting)}


if __name__ == "__main__":  # python -m fullride.pipeline URL: judge one official page with the saved profile
    import json
    import sys

    from . import profile as profiles

    person = profiles.load()
    if len(sys.argv) != 2 or not person:
        sys.exit("Fill in your profile in the app first, then run: python -m fullride.pipeline <official page address>")
    sys.stdout.reconfigure(encoding="utf-8")
    run_id = create(person, "quick")
    one = Run(run_id)
    one.say = print
    home = discover.make_plan(one.about, today(), {**one.mode, "queries": 1}).home
    one.state["home"] = home.model_dump()
    one.stage = "read"
    lead_id = db.execute("INSERT INTO leads (run_id, name, funder, country, url, owner, angle) VALUES (?, ?, '', '', ?, "
                         "'funder', 6)", run_id, sys.argv[1], sys.argv[1])
    one.state["chosen"] = [lead_id]
    one.state["discovery_end"] = "one address was given by hand"
    reason = one.go()
    db.execute("UPDATE runs SET status = 'done', stop_reason = ?, finished = ? WHERE id = ?", reason, db.now(), run_id)
    lead = db.row("SELECT * FROM leads WHERE id = ?", lead_id)
    print(lead["error"] or json.dumps(db.loads(lead["result"]), indent=1, ensure_ascii=False))
