// Page text and model text only ever enter the page through text nodes, so it cannot become markup.
const main = document.getElementById("main");
const token = document.querySelector("meta[name=session-token]").content;
let live = null, timer; // the open progress stream and its counters

function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === false || value == null) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "value") node.value = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
  return node;
}

function link(url, text) { // only http and https addresses become links
  return /^https?:\/\//i.test(url ?? "") ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text ?? url)
    : h("span", {}, text ?? url ?? "");
}

let ai = { name: "Claude", claude: true, problem: null }; // who receives the text; every /state answer says so

async function api(path, method = "GET", body) {
  let reply;
  try {
    reply = await fetch(`/api${path}`, { method, body: body instanceof Blob ? body : body && JSON.stringify(body),
      headers: { "X-Session-Token": token, ...(body && { "Content-Type": "application/json" }) } });
  } catch {
    throw new Error("Fullride is not running. Start it again with: python run.py");
  }
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "Some fields need another look.");
    error.fields = Array.isArray(data.detail) ? data.detail : [];
    throw error;
  }
  if (path === "/state") ai = data.ai;
  return data;
}

let toastTimer;
function toast(text) {
  document.getElementById("toast").textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { document.getElementById("toast").textContent = ""; }, 6000);
}

const act = (work) => async (event) => { // a button that cannot be pressed twice and reports errors
  const button = event.currentTarget;
  event.preventDefault();
  button.disabled = true;
  button.parentElement.querySelector(":scope > .problem")?.remove();
  try { await work(button); } catch (error) { button.parentElement.append(h("p", { class: "problem", role: "alert" }, error.message)); } finally { button.disabled = false; }
};

const day = (iso) => iso ? new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB",
  { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "";
const clock = (iso) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
const moment = (iso) => iso ? new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "";
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const left = (days) => days < 0 ? `closed ${plural(-days, "day")} ago` : days === 0 ? "closes today" : `${plural(days, "day")} left`;
const notice = (kind, ...children) => h("div", { class: `notice ${kind}` }, ...children);
const facts = (pairs) => h("dl", { class: "facts" }, pairs.filter(([, v]) => v != null && v !== "")
  .map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));

// ---------- small parts ----------

const ICONS = {
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16.2 16.2 21 21", list: "M4 6h16M4 12h16M4 18h10", bookmark: "M6 4h12v17l-6-4.5L6 21z",
  user: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21c.8-4 4-6 8-6s7.200 2 8 6", file: "M14 3H6v18h12V7zM14 3v4h4M9 13h6M9 17h4",
  back: "M19 12H5M11 6l-6 6 6 6", out: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6", again: "M20 12a8 8 0 1 1-2.500-5.800M20 3v4.500h-4.500",
  calendar: "M4 6h16v15H4zM4 11h16M8 3v5M16 3v5",
  pass: "M4.500 12.500 10 18 20 6.500", unknown: "M8.500 9a3.500 3.500 0 1 1 5.200 3c-1.200.7-1.700 1.300-1.700 2.700M12 18.700v.1", fail: "M6 6l12 12M18 6 6 18",
  Match: "M4.500 12.500 10 18 20 6.500", Check: "M8.500 9a3.500 3.500 0 1 1 5.200 3c-1.200.7-1.700 1.300-1.700 2.700M12 18.700v.1", Later: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7.500V12l3 2", No: "M6 6l12 12M18 6 6 18",
};
function svg(tag, props, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(props)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}
const icon = (name, extra = "") => svg("svg", { viewBox: "0 0 24 24", class: `icon ${extra}`, "aria-hidden": "true" }, svg("path", { d: ICONS[name] }));

// One pen for each thing in the CV, on every screen. The programme's words get the same pen, so the eye can pair them.
// The AI words the same thing differently each time, so two texts that share enough of their longer words count as one.
const PENS = 6, skills = [];
function penOf(skill) {
  const words = new Set((skill.toLowerCase().match(/[\p{L}\d+#]{4,}/gu) ?? [skill]).map((w) => w.slice(0, 6)));
  const alike = skills.map((seen) => [...words].filter((w) => seen.has(w)).length / Math.min(words.size, seen.size)), best = Math.max(...alike);
  const at = best >= 0.4 ? alike.indexOf(best) : skills.push(words) - 1;
  return `pen${at % PENS}`;
}
const pen = (text, skill = text) => h("mark", { class: penOf(skill) }, text);
const bySkill = (points) => [...Map.groupBy(points, (p) => p.yours)];

const FIT_WORD = { strong: "Strong fit", good: "Good fit", open: "You pick the programme", unclear: "Fit unclear", weak: "Weak fit" };
const FIT_BARS = { strong: 3, good: 2, weak: 1 };
const fitBadge = (level) => h("span", { class: "fit" }, FIT_BARS[level] && svg("svg", { viewBox: "0 0 17 15", "aria-hidden": "true" },
  ...[0, 1, 2].map((i) => svg("rect", { x: i * 6, y: 10 - i * 5, width: 4.5, height: 5 + i * 5, rx: 1, class: i < FIT_BARS[level] ? "on" : "" }))), FIT_WORD[level]);
const verdict = (v) => h("span", { class: `verdict v-${v}` }, icon(v), v);
const path = (at) => h("ol", { class: "path", "aria-label": "Steps" }, ["Your CV", "What it says", "Your matches"].map((name, i) =>
  h("li", { "aria-current": i === at && "step" }, name)));
const shut = (title, ...children) => h("details", {}, h("summary", {}, title), ...children);

// ---------- search ----------

const describe = (p) => facts([
  ["Studying", [p.degree, p.nationality].filter(Boolean).join(", ")],
  ["Graduating", p.graduation_date ? day(p.graduation_date) : "Not in the CV"], ["Fields", (p.fields ?? []).join(", ")],
  ["Grade", p.grade && `${p.grade}${p.grade_scale ? ` of ${p.grade_scale}` : ""}`],
  ["English", p.english_score && `${p.english_test ?? ""} ${p.english_score}`],
  ["Looking for", [p.masters_only && "master's", p.full_funding_only && "fully funded, small fee fine",
    p.english_only && "in English"].filter(Boolean).join(", ") || "any scholarship"],
  ["Leaving out", (p.excluded_countries ?? []).join(", ")]]);

async function searchScreen() {
  const { profile, modes, angles, runs } = await api("/state");
  const last = runs[0], view = h("div", {});
  if (last?.status === "running") return [path(2), progress(last)];
  const alarm = ai.problem && notice("bad", h("p", {}, h("b", {}, "Searching cannot work yet. "), ai.problem));
  const analysed = (found) => {
    view.replaceChildren(...analysis(found, profile, modes, angles));
    document.title = "What your CV says · Fullride";
    window.scrollTo(0, 0);
    view.querySelector("h1").focus();
  };

  if (!profile) {
    view.append(path(0), h("h1", {}, "Start with your CV"), h("p", { class: "lead" }, "Fullride reads it, works out what you are good at, and searches the live web ",
      "for funded master's programmes that match."), ...cvBox(analysed), h("p", { class: "small quiet" }, "No CV at hand? ", h("a", { href: "#/profile" }, "Fill in a form instead"), "."));
    return [alarm, view];
  }
  const unfinished = last && last.status !== "done" && notice("bad", h("p", {}, h("b", {}, "The last search did not finish. "), last.stop_reason),
    h("div", { class: "row" }, h("button", { onclick: act(async () => { await api(`/runs/${last.id}/resume`, "POST"); route(); }) }, "Resume it"),
      h("a", { href: `#/results/${last.id}` }, "See what was found")));
  view.append(h("h1", {}, "Find scholarships that match you"), ...[unfinished, h("div", { class: "desk" },
    h("section", {}, h("h2", {}, profile.background ? "Is there a newer CV?" : "Add your CV"),
      h("p", { class: "quiet" }, profile.background ? "Add it first, and Fullride updates what it looks for."
        : "Without it, Fullride only knows your field. With it, every programme is compared with what you have done."), ...cvBox(analysed, true),
      searchForm(modes, angles)),
    h("section", {}, h("h2", {}, "Searching as"), describe(profile), h("p", { class: "small" }, h("a", { href: "#/profile" }, "Change details")))),
  last?.status === "done" && h("p", {}, h("a", { href: `#/results/${last.id}` }, `Open your last results, ${moment(last.finished)}`))].filter(Boolean));
  return [alarm, view];
}

function analysis({ strengths = [], work_note: note, ...values }, profile, modes, angles) {
  const now = { ...NEW_PROFILE, ...profile, ...values };
  skills.length = 0; // a CV just read starts its colours over
  const { form, save } = profileForm(now);
  const missing = ["graduation_date", "fields"].filter((n) => !form.elements[n].value);
  return [path(1), h("h1", { tabindex: -1 }, "What your CV says about you"), h("div", { class: "split" },
    h("section", {}, h("h2", {}, "Your strongest points"), h("ul", { class: "points" }, strengths.map((t) => h("li", {}, pen(t)))),
      now.background && shut("Read the full summary", h("p", {}, now.background), h("p", { class: "small quiet" }, "Programmes are compared with this text."))),
    h("section", {}, h("h2", {}, "The facts"), describe(now), note && h("p", { class: "small quiet" }, `Work hours are an estimate. ${note}`))),
  missing.length > 0 && notice("bad", h("p", {}, h("b", {}, "Your CV does not say: "), missing.map((n) => labelOf(form, n)).join(", "), ". Please add it below.")),
  h("details", { open: missing.length > 0 }, h("summary", {}, "Something wrong? Correct it"), form),
  searchForm(modes, angles, save), h("button", { class: "text", onclick: () => route() }, "Use another CV")].filter(Boolean);
}

function searchForm(modes, angles, before = async () => {}) {
  const all = Object.keys(angles).length;
  const options = Object.entries(modes).map(([id, m]) => h("label", { class: "mode" },
    h("input", { type: "radio", name: "mode", value: id, checked: id === "quick" }), h("b", {}, m.label),
    h("span", {}, m.angles.length === all ? "Looks everywhere, until little new turns up." : "A first look, not the full picture."),
    h("span", {}, `Reads up to ${m.leads} scholarships. At most ${m.minutes} minutes and ${ai.claude ? `$${m.cost_usd.toFixed(2)} of usage` : `${m.tokens / 1e6} million tokens`}.`)));
  const form = h("form", { onsubmit: (e) => e.preventDefault() },
    h("fieldset", {}, h("legend", {}, "How far should it look?"), h("div", { class: "modes" }, options)),
    h("div", { class: "row" }, h("button", { class: "go big", type: "submit", onclick: act(async () => {
      await before();
      await api("/runs", "POST", { mode: form.elements.mode.value });
      await route();
      window.scrollTo(0, 0);
    }) }, "Find my scholarships")),
    h("p", { class: "small quiet" }, ai.claude ? "The dollar figure is Claude Code's own estimate. With a Claude plan it counts towards your plan's limits and is not a separate bill."
      : `This search uses ${ai.name}. If that service charges per token, it costs money, so check its prices first.`));
  return form;
}

const STAGES = { plan: "Plan where to look", discover: "Search the web", sites: "Find the official pages", read: "Read them and check the rules", programmes: "Match programmes to your CV" };

function progress(run) {
  const log = h("ol", { class: "log", reversed: true }), now = h("p", { role: "status", "aria-live": "polite" }, "Starting…");
  const stages = Object.fromEntries(Object.entries(STAGES).map(([id, name]) => [id, h("li", {}, name)]));
  const tally = h("p", { class: "tally" }, "Nothing found yet.");
  const box = h("section", {}, h("h1", {}, "Searching for your matches"),
    h("p", { class: "lead" }, run.mode === "quick" ? "A quick search usually takes about 10 minutes. You can leave this page open and do something else."
      : "A deep search can take more than an hour. You can leave this page open and do something else."),
    h("ol", { class: "stages" }, Object.values(stages)),
    tally,
    h("div", { class: "row" }, h("a", { class: "button", href: `#/results/${run.id}` }, "See results so far"), h("button", { onclick: act(async (b) => {
      b.textContent = "Stopping…";
      try { await api(`/runs/${run.id}/stop`, "POST"); } catch (error) { b.textContent = "Stop and keep results"; throw error; }
      location.hash = `#/results/${run.id}`;
    }) }, "Stop and keep results")),
    shut("Everything it has done", log));
  const look = async () => { // which stage it is at, and how far it got
    const state = await api(`/runs/${run.id}`).catch(() => null);
    if (!state) return;
    const names = Object.keys(STAGES), at = names.indexOf(state.run.stage);
    names.forEach((name, i) => { stages[name].className = i < at ? "past" : i === at ? "now" : ""; });
    if (at >= 0 && now.parentNode !== stages[names[at]]) stages[names[at]].append(now);
    if (state.coverage.leads) tally.textContent = `So far: ${plural(state.coverage.leads, "scholarship")} found, ${plural(state.coverage.pages_read, "page")} read, `
      + `${state.results.filter((r) => r.verdict).length} checked against your profile.`;
  };
  look();
  timer = setInterval(look, 4000);
  let latest = "", waiting = false;
  live = new EventSource(`/api/runs/${run.id}/events`);
  live.onmessage = (message) => {
    const event = JSON.parse(message.data);
    log.prepend(h("li", {}, h("time", {}, clock(event.at)), h("span", {}, event.text)));
    latest = event.text;
    if (waiting) return;
    waiting = true; // at most one spoken line every 2 seconds, always the newest one
    setTimeout(() => { now.textContent = latest.length > 150 ? `${latest.slice(0, 150)}…` : latest; waiting = false; }, 2000);
  };
  live.addEventListener("end", () => { live.close(); location.hash = `#/results/${run.id}`; });
  return box;
}

// ---------- results ----------

const filters = { fit: "", verdict: "", country: "" };
const MEANING = { Match: "Every rule passes on official pages.", Check: "Nothing speaks against you, but something is still open.",
  Later: "You can enter, but only in a later round.", No: "A rule keeps you out. The reason is on each one." };

async function resultsScreen(id) {
  if (!id) {
    const { runs } = await api("/state");
    if (!runs.length) return [h("div", { class: "empty" }, h("h1", {}, "No matches yet"), h("p", { class: "lead" }, "Give Fullride your CV and start a search. What it finds appears here."),
      h("a", { class: "button go", href: "#/" }, "Start with your CV"))];
    id = runs[0].id;
  }
  const { run, results, coverage, previous, not_found_this_time: gone } = await api(`/runs/${id}`);
  const read = results.filter((r) => r.verdict), unread = results.filter((r) => !r.verdict && r.error);
  const waiting = results.filter((r) => !r.verdict && !r.error), counts = coverage.verdicts;
  const parts = [h("h1", {}, "Programmes that fit you"), h("p", { class: "quiet" }, `Best fit first. From your ${run.mode} search of ${moment(run.started)}.`)];
  if (run.status === "running") parts.push(notice("", h("p", {}, "This search is still running. ", h("a", { href: "#/" }, "Watch it"))));
  else if (run.status !== "done") parts.push(notice("bad",
    h("p", {}, h("b", {}, run.status === "stopped" ? "You stopped this search." : "This search did not finish. "), run.status !== "stopped" && run.stop_reason,
      " What you see below was found before that."),
    h("div", { class: "row" }, h("button", { onclick: act(async () => { await api(`/runs/${run.id}/resume`, "POST"); location.hash = "#/"; }) }, "Resume"))));

  if (read.length) {
    const countries = [...new Set(read.flatMap((r) => (r.country ?? "").split(/[,;]/).map((c) => c.trim()).filter(Boolean)))].sort();
    if (!countries.includes(filters.country)) filters.country = "";
    if (!counts[filters.verdict]) filters.verdict = "";
    const list = h("div", { role: "status" });
    const tabs = [["", "All", read.length], ...Object.entries(counts).map(([v, n]) => [v, v, n])].map(([value, name, n]) =>
      h("button", { value, disabled: !n, onclick: () => {
        filters.verdict = value;
        draw();
      } }, `${name} ${n}`));
    const pick = (name, label, options) => h("label", {}, h("select", { "aria-label": label, onchange: (e) => { filters[name] = e.target.value; draw(); } },
      h("option", { value: "" }, label), options.map((o) => h("option", { value: o, selected: filters[name] === o }, FIT_WORD[o] ?? o))));
    const means = h("p", { class: "small quiet" });
    const draw = () => {
      tabs.forEach((t) => t.setAttribute("aria-pressed", String(t.value === filters.verdict)));
      means.textContent = MEANING[filters.verdict] ?? (counts.Match || !counts.Check ? "" : "No full Match yet. That needs official words about your own intake, and rounds more than a year away "
        + "are usually not announced. Start with Check: nothing speaks against you there.");
      const fits = (r) => !filters.fit || [r.fit, ...r.programmes].some((f) => f?.level === filters.fit);
      const seen = read.filter((r) => fits(r) && (!filters.verdict || r.verdict === filters.verdict) && (!filters.country || (r.country ?? "").includes(filters.country)));
      const out = filters.verdict ? [] : seen.filter((r) => r.verdict === "No"), top = seen.filter((r) => !out.includes(r));
      list.replaceChildren(...[top.length ? h("ul", { class: "hits" }, top.map(resultRow)) : h("p", {}, "Nothing fits these filters. ", h("button", { onclick: () => { Object.assign(filters, { fit: "", verdict: "", country: "" }); route(); } }, "Show everything")),
        out.length && shut(`Ruled out for you (${out.length})`, h("ul", { class: "hits" }, out.map(resultRow)))].filter(Boolean));
    };
    parts.push(h("div", { class: "tools" }, h("div", { class: "tabs", role: "group", "aria-label": "Verdict" }, tabs),
      pick("fit", "Any fit", Object.keys(FIT_WORD)), countries.length > 1 && pick("country", "Any country", countries)));
    parts.push(means, list);
    draw();
  } else {
    parts.push(notice("", h("p", {}, run.status === "running" ? "Nothing has been read yet. The first results take a few minutes."
      : `No scholarship was read in this search. It ran ${plural(coverage.queries.length, "query", "queries")} and found `
      + `${plural(coverage.leads, "lead")}. The details are below.`)));
  }
  if (previous) parts.push(h("h2", {}, "Since the last search"), h("p", {}, `Compared with ${moment(previous.started)}: `,
    `${read.filter((r) => r.change === "New").length} new, ${read.filter((r) => r.change?.startsWith("Changed")).length} changed, `,
    `${gone.length} not found this time.`), gone.length > 0 && shut("Not found this time",
    h("p", {}, "They may still exist. This search did not come across them."), h("ul", { class: "dots" }, gone.map((n) => h("li", {}, n)))));
  if (unread.length || waiting.length) parts.push(h("h2", {}, "Found, but not checked"), h("p", { class: "quiet" }, "Nothing is claimed about these. Open them yourself if a name looks right."),
    unread.length > 0 && shut(`Page could not be read (${unread.length})`, h("ul", { class: "dots" }, unread.map((r) => h("li", {}, h("a", { href: `#/lead/${r.id}` }, r.name), ". ", r.error, " ",
      r.url && link(r.url, "Open page"))))),
    waiting.length > 0 && shut(`No room left in this search (${waiting.length})`, h("ul", { class: "dots" }, waiting.map((r) =>
      h("li", {}, h("a", { href: `#/lead/${r.id}` }, r.name), r.country && `. ${r.country}`)))));
  return [...parts, coverageBlock(coverage)];
}

function resultRow(r) {
  const meets = bySkill(r.fit?.points ?? []).slice(0, 3), open = r.why?.startsWith("Still unknown: ") && r.why.split(", ").length;
  return h("li", {}, h("div", {}, h("h3", {}, h("a", { href: `#/lead/${r.id}` }, r.name)),
    h("div", { class: "topline" }, r.fit && fitBadge(r.fit.level), r.country && h("span", {}, r.country), r.change && h("span", { class: "new" }, r.change)),
    r.programmes.length ? h("ul", { class: "picks" }, r.programmes.slice(0, 3).map((p) => h("li", {}, h("b", {}, p.name), h("span", { class: "quiet" }, p.university), fitBadge(p.level))))
      : r.fit && h("p", { class: "clamp" }, r.fit.why.split(/(?<=[.!?])\s/)[0]),
    meets.length > 0 && h("ul", { class: "meets", "aria-label": "Meets your CV" }, meets.map(([yours]) => h("li", {}, h("i", { class: penOf(yours) }), yours))),
    h("p", { class: "small quiet" }, verdict(r.verdict), " ", open ? `${plural(open, "question")} still open.` : r.why, r.old_intake && " Its page describes an older intake.")),
  h("div", { class: "hit-side" }, r.round ? [h("p", {}, "Deadline ", h("span", { class: "date" }, day(r.round.deadline))),
    h("p", {}, r.round.projected && h("span", { class: "guess" }, "Projected, "), left(r.round.days_left))] : h("p", {}, "No deadline found"),
  h("p", { class: "money" }, r.money)));
}

function coverageBlock(c) {
  return [h("h2", {}, "What was searched"), h("p", { class: "quiet" }, c.incomplete && h("b", {}, "This search is incomplete. "),
    `It ran ${plural(c.queries.length, "query", "queries")}, found ${plural(c.leads, "lead")} and read ${plural(c.pages_read, "page")}. Scholarships it did not reach may exist.`),
  shut("Show the details", facts([["Why it stopped", c.why_stopped ?? "Still running"], ["Pages that failed", String(c.pages_failed)], ["Scholarships not readable", String(c.leads_unread)],
    ["Leads not checked", String(c.leads_waiting)],
    ["Catalogues", c.catalogues.length ? h("ul", { class: "dots" }, c.catalogues.map((k) => h("li", {}, link(k.url, k.name),
      `: ${plural(k.pages, "page")}, ${plural(k.picked, "programme")} kept, ${k.end ?? "not finished"}`))) : "None found"],
    ["Usage", `${plural(c.usage.calls ?? 0, "AI call")} (${c.usage.failed ?? 0} failed), ${plural(c.usage.searches ?? 0, "web search", "web searches")}, `
      + `${c.usage.tokens ? `${c.usage.tokens.toLocaleString("en-GB")} tokens` : `about $${(c.usage.cost_usd ?? 0).toFixed(2)}`}, ${c.minutes} minutes`],
    ["Angles", h("ul", { class: "dots" }, c.angles.map((a) => h("li", {}, `${a.name}: ${plural(a.leads, "lead")}`)), c.angles_skipped.map((a) => h("li", {}, `${a}: not searched in this mode`)))],
    ["Queries", c.queries.length > 0 && h("ul", { class: "dots" }, c.queries.map((q) => h("li", {}, q)))]])),
  c.failures.length > 0 && shut(`Problems (${c.failures.length})`, h("ul", { class: "dots" }, c.failures.map((f) => h("li", {}, f))))];
}

// ---------- one scholarship ----------

const source = (e) => h("cite", {}, e.intake && `About the ${e.intake} intake${e.old ? ", an older one" : ""}. `, e.official ? "Official page: " : "Not confirmed as official: ", link(e.url));
const quote = (e) => h("blockquote", {}, `“${e.quote}”`, source(e));
const pairs = (points) => h("ul", { class: "pairs" }, bySkill(points).map(([yours, theirs]) => h("li", {},
  h("div", {}, h("span", { class: "who" }, "Your CV"), pen(yours)),
  h("div", {}, h("span", { class: "who" }, "Their page"), theirs.map((e) => h("blockquote", {}, pen(e.quote, yours), source(e)))))));
const RULE_ORDER = { fail: 0, unknown: 1, pass: 2 };
const ruleRow = (rule) => h("li", {}, icon(rule.status, `s-${rule.status}`), h("div", {}, h("h3", {}, rule.label, h("span", { class: "quiet" }, rule.status === "pass" ? "" : rule.status === "fail" ? " (fails)" : " (unknown)")),
  h("p", {}, rule.note), rule.evidence.length > 0 && shut(rule.evidence.length > 1 ? `See the ${rule.evidence.length} quotes` : "See the quote", rule.evidence.map(quote))));

async function leadScreen(id) {
  const lead = await api(`/leads/${id}`), r = lead.result;
  const again = h("button", { onclick: act(async (b) => {
    b.textContent = "Reading again, up to 5 minutes…";
    try { await api(`/leads/${id}/recheck`, "POST"); await route(); toast("Checked again just now."); } finally { b.replaceChildren(icon("again"), "Re-check now"); }
  }) }, icon("again"), "Re-check now");
  const track = h("button", { class: r && "go", disabled: lead.tracked, onclick: async (e) => {
    const b = e.currentTarget;
    try { await api(`/leads/${id}/track`, "POST"); b.textContent = "Tracked"; b.disabled = true; toast("Added to Tracked."); }
    catch (error) { b.parentElement.append(h("p", { class: "problem", role: "alert" }, error.message)); }
  } }, lead.tracked ? "Tracked" : [icon("bookmark"), "Track this"]);
  const top = [h("a", { class: "back", href: `#/results/${lead.run_id}` }, icon("back"), "Back to results"), h("h1", { class: "title" }, lead.name),
    h("p", { class: "quiet" }, [lead.funder, lead.country].filter(Boolean).join(" · "))];
  if (!r) return [...top, lead.error ? notice("bad", h("p", {}, h("b", {}, "Couldn't read. "), lead.error))
    : notice("", h("p", {}, h("b", {}, "Not read yet. "), "The search found this but did not read it. Press Re-check now to read it.")),
  lead.url && h("p", {}, "Read it yourself: ", link(lead.url)), h("div", { class: "row" }, lead.url && again, track)];

  const round = r.round, official = link(lead.url, "Open official page");
  official.className = "button";
  official.prepend(icon("out"));
  const dock = h("aside", { class: "dock", "aria-label": "Verdict and dates" }, verdict(r.verdict), h("p", { class: "small" }, r.why),
    h("h2", {}, "Do this next"), h("p", {}, r.next),
    h("div", { class: "terms" }, h("div", {}, h("h2", {}, "Deadline"), round ? [h("p", { class: "date" }, day(round.deadline)), h("p", { class: "small quiet" }, round.projected && h("span", { class: "guess" }, "Projected, not confirmed. "), left(round.days_left))]
      : h("p", {}, "No date found")),
      h("div", {}, h("h2", {}, "Money"), h("p", {}, r.money))), h("div", { class: "buttons" }, track, official, again), h("p", { class: "small quiet" }, `Last checked ${moment(r.checked)}`));

  const care = [...r.warnings, ...(r.old_intake ? ["The pages describe an older intake. Rules and money may have changed."] : [])];
  const body = [care.length > 0 && notice("", care.length > 1 ? h("ul", { class: "dots" }, care.map((w) => h("li", {}, w))) : h("p", {}, care[0]))];
  if (r.fit) body.push(h("h2", {}, "Where you and it meet"), h("div", { class: "topline" }, fitBadge(r.fit.level)), h("p", {}, r.fit.why),
    r.fit.points.length > 0 && pairs(r.fit.points), r.fit.gap && h("p", {}, h("b", {}, "What may be missing: "), r.fit.gap),
    h("p", { class: "small quiet" }, "This is the AI's opinion about the content. It does not change the verdict."));
  if (r.programmes) body.push(h("h2", {}, "Programmes you could choose"), r.programmes.length
    ? [h("p", { class: "quiet" }, "Fullride read these programme pages. It did not check that this scholarship can be used for them, so ask the university first."),
      r.programmes.map((p) => h("section", { class: "programme" }, h("h3", {}, link(p.url, p.name)), h("div", { class: "topline" }, fitBadge(p.level), h("span", {}, p.university)),
        h("p", {}, p.why), p.gap && h("p", {}, h("b", {}, "What may be missing: "), p.gap), !p.english && h("p", { class: "small guess" }, "The pages we read do not say that it is taught in English."),
        shut("Where it meets your CV", pairs(p.points), p.english && quote(p.english))))]
    : h("p", {}, "No programme that clearly fits you was found this time. Press Re-check now to look again."));

  const rules = [...r.rules].sort((a, b) => RULE_ORDER[a.status] - RULE_ORDER[b.status]), passed = rules.filter((x) => x.status === "pass"), open = rules.filter((x) => x.status !== "pass");
  body.push(h("h2", {}, "Can you apply?"), h("p", { class: "quiet" }, `${passed.length} of ${rules.length} rules pass.`, open.length > 0 && " Look at these first:"),
    open.length > 0 && h("ul", { class: "rules" }, open.map(ruleRow)), passed.length > 0 && shut(plural(passed.length, "rule passes", "rules pass"), h("ul", { class: "rules" }, passed.map(ruleRow))));
  if (r.conflicts.length) body.push(h("h2", {}, "The pages are not clear about this"), r.conflicts.map((c) => notice("bad", h("p", {}, h("b", {}, c.label)),
    [...new Map(c.evidence.map((e) => [e.quote + e.url, e])).values()].map(quote)))); // two values can come from one sentence
  if (round) body.push(h("h2", {}, "Steps and dates"), round.projected && h("p", { class: "guess" }, "These dates repeat the last known round. They are Projected, not confirmed."),
    h("ol", { class: "line" }, [...(round.opens ? [{ name: "Applications open", date: round.opens }] : []), ...round.steps,
      { name: "Applications close", date: round.closes }, ...(round.start ? [{ name: "Studies start", date: round.start }] : [])]
      .map((s) => h("li", {}, h("time", {}, day(s.date)), h("span", {}, s.name)))));
  body.push(h("h2", {}, "Documents"), r.documents.length ? h("ul", { class: "dots" }, r.documents.map((d) => h("li", {}, d.value, d.label && ` (${d.label})`)))
    : h("p", { class: "quiet" }, "The pages we read do not list documents."),
  shut("Pages read and claims thrown away", h("ul", { class: "dots" }, lead.pages.map((p) => h("li", {}, link(p.url), p.error ? `. Couldn't read: ${p.error}` : `. Read ${moment(p.fetched)}`))),
    r.rejected.length ? [h("p", {}, "The AI also made these claims. They were dropped because the page does not prove them."),
      h("ul", { class: "dots" }, r.rejected.map((c) => h("li", {}, `${c.field.replaceAll("_", " ")}: ${c.value}. ${c.why}`)))] : h("p", {}, "No claims were thrown away.")));
  return [...top, h("div", { class: "lead-page" }, dock, h("div", { class: "body" }, body))];
}

// ---------- tracked ----------

async function trackedScreen() {
  const { items, statuses } = await api("/tracked");
  if (!items.length) return [h("div", { class: "empty" }, h("h1", {}, "Nothing tracked yet"), h("p", { class: "lead" }, "Open a result and press Track this. Its date, your next step and your notes are kept here."),
    h("a", { class: "button go", href: "#/results" }, "Go to results"))];
  return [h("h1", {}, "Tracked"), h("p", { class: "quiet" }, "Your own list, nearest date first. Fullride never applies for you."),
    h("div", { class: "row" }, h("a", { class: "button", href: "/api/calendar.ics", download: "fullride.ics" }, icon("calendar"), "Export dates to calendar")),
    items.map((item) => {
      const address = `/tracked/${encodeURIComponent(item.key)}`;
      const form = h("form", { class: "kept", onsubmit: (e) => e.preventDefault() },
        h("div", {}, h("span", { class: "date" }, item.date ? day(item.date) : "No date"), item.projected ? h("p", { class: "small guess" }, "Projected, not confirmed") : "",
          h("p", { class: "small quiet" }, item.country)),
        h("div", {}, h("h2", {}, h("a", { href: `#/lead/${item.lead_id}` }, item.name)),
          h("div", { class: "pair" },
            field("Status", h("select", { name: "status" }, statuses.map((s) => h("option", { value: s, selected: s === item.status }, s)))),
            field("Date", h("input", { type: "date", name: "date", value: item.date ?? "" }))),
          field("Next action", h("input", { name: "next_action", maxlength: 300, value: item.next_action })),
          field("Notes", h("textarea", { name: "notes", rows: 2, maxlength: 5000, value: item.notes })),
          h("div", { class: "row" }, h("button", { onclick: act(async () => {
            const data = Object.fromEntries(new FormData(form));
            await api(address, "PUT", { ...data, date: data.date || null });
            await route();
            toast("Saved.");
          }) }, "Save"), h("button", { type: "button", class: "text", onclick: act(async () => {
            if (!confirm(`Stop tracking “${item.name}”? Your notes for it will be deleted.`)) return;
            await api(address, "DELETE");
            route();
          }) }, "Stop tracking"))));
      return form;
    })];
}

// ---------- CV and profile ----------

const field = (label, input, hint) => h("label", { class: "field" }, h("span", {}, label), hint && h("small", {}, hint), input);

const NEW_PROFILE = { masters_only: true, full_funding_only: true, english_only: true };
const labelOf = (form, name) => form.elements[name]?.closest("label")?.querySelector("span")?.textContent ?? name;

function cvBox(done, slim = false) {
  const text = h("textarea", { name: "cv", rows: 12, "aria-label": "CV text" }), told = h("div", { role: "status" });
  const title = h("b", {}, slim ? "Choose the newer CV" : "Drop your CV here, or choose a file"), summary = h("summary", {}, "Paste the text instead");
  const go = h("button", { class: "go", onclick: act(async (b) => {
    if (text.value.trim().length < 100) throw new Error("Choose your CV file or paste its text first.");
    b.textContent = "Analysing, about half a minute…";
    try { done(await api("/cv/read", "POST", { text: text.value })); } finally { b.textContent = "Analyse my CV"; }
  }) }, "Analyse my CV");
  const sheet = h("details", { class: "sheet" }, summary, h("p", { class: "small quiet" }, `${ai.name} gets exactly this text. `, "Email, phone, links, birth date and a name on the first line are taken out. ",
    "Delete anything else you do not want to send."), text, h("div", { class: "row" }, go));
  const read = async (file) => {
    if (!file) return;
    title.textContent = "Reading the file…";
    told.replaceChildren();
    try {
      text.value = (await api("/cv/text", "POST", file)).text;
      title.textContent = file.name;
      summary.textContent = "Check the text, then analyse it";
      sheet.open = true;
      go.focus();
    } catch (error) {
      title.textContent = "Choose another file";
      told.replaceChildren(notice("bad", h("p", {}, error.message)));
    }
  };
  const input = h("input", { type: "file", accept: ".pdf,.txt", onchange: () => read(input.files[0]) });
  const over = (on) => (e) => { e.preventDefault(); drop.classList.toggle("over", on); };
  const drop = h("label", { class: `drop ${slim ? "slim" : ""}`, ondragover: over(true), ondragleave: over(false), ondrop: (e) => { over(false)(e); read(e.dataTransfer.files[0]); } },
    icon("file"), h("span", {}, title, h("span", { class: "small quiet" }, "PDF or text file. Opened on this computer and not kept.")), input);
  return [drop, told, sheet];
}

async function profileScreen() {
  const { profile } = await api("/state"), { form, save } = profileForm(profile ?? NEW_PROFILE);
  form.append(h("div", { class: "row" }, h("button", { class: "go big", onclick: act(async () => {
    await save();
    toast("Profile saved.");
    location.hash = "#/";
  }) }, "Save profile")));
  return [h("h1", {}, "Profile"), h("p", { class: "lead" }, "Filled in from your CV. ", h("a", { href: "#/" }, "Upload a CV"), " or change it by hand."), form];
}

function profileForm(p) {
  const text = (name, label, hint, props) => field(label, h("input", { name, value: p[name] ?? "", autocomplete: "off", ...props }), hint);
  const number = (name, label, hint) => text(name, label, hint, { type: "number", step: "any", min: 0, inputmode: "decimal" });
  const list = (name, label, hint, props) => field(label, h("input", { name, value: (p[name] ?? []).join(", "), autocomplete: "off", ...props }), hint);
  const tick = (name, label) => h("label", { class: "tick" }, h("input", { type: "checkbox", name, checked: p[name] }), label);
  const part = (title, about, ...fields) => h("section", { class: "part" }, h("div", {}, h("h2", {}, title), about && h("p", {}, about)), h("div", {}, fields));
  const pair = (...fields) => h("div", { class: "pair" }, fields);
  const problem = h("div", { role: "alert" });
  const form = h("form", { novalidate: true, onsubmit: (e) => e.preventDefault() },
    part("Needed", "A search cannot start without these two.", pair(text("graduation_date", "Expected graduation date", null, { type: "date", required: true }),
      list("fields", "Fields of interest", "Separate with commas", { required: true }))),
    part("What you bring", "Every programme is compared with this, so say what you want to do next.", field("Background",
      h("textarea", { name: "background", rows: 9, maxlength: 4000, value: p.background ?? "" }), `Skills, projects, courses and interests. Sent to ${ai.name} during a search`)),
    part("Studies", "Leave a field empty if you are not sure. Results then say which one would settle an open question.",
      pair(text("degree", "Degree"), text("university", "University", "Not sent during a search"), text("degree_country", "Country where the degree is issued"),
        number("grade", "Grade"), number("grade_scale", "Best possible grade", "For example 4 or 10"), number("class_rank_percent", "Class rank", "Top how many percent, for example 10"),
        text("english_test", "English test", "For example IELTS"), number("english_score", "English score"), number("work_hours", "Work hours before graduation", "One full-time year is about 1,920. Write 0 if none"))),
    part("About you", "Some scholarships depend on where you are from or how old you are.", pair(text("nationality", "Nationality", "The country, for example Kenya"),
      text("birth_date", "Birth date", "Only used on this computer, never sent to the AI", { type: "date" }),
      field("Countries you lived in", h("input", { name: "lived", value: (p.lived ?? []).map((s) => `${s.country} ${s.months}`).join(", ") }), "Country and months, for example: Chile 6, Peru 12"))),
    part("What to look for", null, tick("masters_only", "Master's only"), tick("full_funding_only", "Tuition and living costs paid for the whole degree. A small or symbolic fee is fine"), tick("english_only", "Taught in English only"),
      pair(list("preferred_countries", "Preferred countries", "Separate with commas"), list("excluded_countries", "Excluded countries", "Separate with commas"))),
    problem);
  const save = async () => {
    form.querySelectorAll("[aria-invalid]").forEach((n) => n.removeAttribute("aria-invalid"));
    problem.replaceChildren();
    try {
      await api("/profile", "PUT", readProfile(form));
    } catch (error) {
      const names = [...new Set((error.fields ?? []).map((f) => f.loc[1]))];
      names.forEach((n) => form.elements[n]?.setAttribute("aria-invalid", "true"));
      problem.replaceChildren(notice("bad", h("p", {}, names.length
        ? `Check these fields: ${names.map((n) => labelOf(form, n)).join(", ")}.` : error.message)));
      form.closest("details")?.setAttribute("open", "");
      form.elements[names[0]]?.focus();
      throw error;
    }
  };
  return { form, save };
}

function readProfile(form) {
  const data = Object.fromEntries(new FormData(form));
  const split = (v) => v.split(",").map((s) => s.trim()).filter(Boolean);
  for (const name of ["fields", "preferred_countries", "excluded_countries"]) data[name] = split(data[name]);
  for (const name of ["birth_date", "grade", "grade_scale", "class_rank_percent", "english_score", "work_hours"]) data[name] = data[name] || null;
  for (const name of ["masters_only", "full_funding_only", "english_only"]) data[name] = form.elements[name].checked;
  data.lived = split(data.lived).map((s) => { const m = s.match(/^(.*?)\s+(\d+(?:\.\d+)?)/); return m ? { country: m[1], months: Number(m[2]) } : { country: s, months: null }; });
  return data;
}

// ---------- navigation ----------

const SCREENS = { "": searchScreen, results: resultsScreen, lead: leadScreen, tracked: trackedScreen, profile: profileScreen };
let visit = 0;

async function route() {
  const mine = ++visit;
  live?.close();
  clearInterval(timer);
  const [, name = "", id] = location.hash.split("/");
  for (const a of document.querySelectorAll(".side nav a")) {
    const here = a.getAttribute("href") === `#/${name === "lead" ? "results" : name}`;
    here ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  }
  let parts;
  try { parts = await (SCREENS[name] ?? searchScreen)(id); } catch (error) {
    parts = [h("h1", {}, "That did not work"), notice("bad", h("p", {}, error.message)), h("button", { onclick: () => route() }, "Try again")];
  }
  if (mine !== visit) return; // the user already went somewhere else
  main.replaceChildren(...parts.flat(Infinity).filter(Boolean));
  you();
  document.title = `${main.querySelector("h1")?.textContent ?? "Search"} · Fullride`;
}

async function you() { // the side panel: what every search is matched against
  const { profile: p } = await api("/state").catch(() => ({}));
  document.getElementById("you").replaceChildren(...(p ? [h("b", {}, p.degree || "Your profile"), p.graduation_date && h("p", { class: "quiet" }, `Graduating ${day(p.graduation_date)}`),
    h("p", {}, (p.fields ?? []).join(", ")), h("a", { href: "#/" }, "Use a newer CV")].filter(Boolean)
    : [h("p", { class: "quiet" }, "No CV yet. Everything here is matched to it.")]));
}

for (const a of document.querySelectorAll("[data-icon]")) a.prepend(icon(a.dataset.icon));
window.addEventListener("hashchange", async () => {
  if (!location.hash.startsWith("#/")) return; // the skip link
  await route();
  window.scrollTo(0, 0);
  main.focus({ preventScroll: true });
});
route();
