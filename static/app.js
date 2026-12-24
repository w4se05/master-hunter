// Page text and model text only ever enter the page through text nodes, so it cannot become markup.
const main = document.getElementById("main");
const token = document.querySelector("meta[name=session-token]").content;
let live = null; // the open progress stream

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
  try { await work(button); } catch (error) { toast(error.message); } finally { button.disabled = false; }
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

// ---------- search ----------

const describe = (p) => facts([
  ["You", [p.nationality || "Nationality not given", p.degree].filter(Boolean).join(", ")],
  ["Graduating", p.graduation_date ? day(p.graduation_date) : "Not in the CV"], ["Fields", (p.fields ?? []).join(", ")],
  ["Grade", p.grade && `${p.grade}${p.grade_scale ? ` of ${p.grade_scale}` : ""}`],
  ["English", p.english_score && `${p.english_test ?? ""} ${p.english_score}`],
  ["Looking for", [p.masters_only && "master's", p.full_funding_only && "fully funded, small fee fine",
    p.english_only && "in English"].filter(Boolean).join(", ") || "any scholarship"],
  ["Leaving out", (p.excluded_countries ?? []).join(", ")]]);

async function searchScreen() {
  const { profile, modes, angles, engine, runs } = await api("/state");
  const last = runs[0];
  const parts = [h("h1", {}, profile ? "Find scholarships that match you" : "Upload your CV. Get the scholarships that match you.")];
  if (!engine) parts.push(notice("bad", h("p", {}, "Claude Code is not installed, so searching cannot work yet. Install it from ",
    link("https://claude.com/claude-code", "claude.com/claude-code"), ", run ", h("code", {}, "claude"), " once to log in, then reload.")));
  if (last?.status === "running") return [...parts, progress(last)];

  const step = h("section", {}); // what comes after the CV: the analysis, then the search
  const read = cvBox(({ strengths = [], work_note: note, ...values }) => {
    const now = { ...NEW_PROFILE, ...profile, ...values };
    const { form, save } = profileForm(now);
    const missing = ["graduation_date", "fields"].filter((n) => !form.elements[n].value);
    step.replaceChildren(...[h("h2", { tabindex: -1 }, "What your CV says about you"), describe(now),
      strengths.length > 0 && h("h3", {}, "Your strongest points"),
      strengths.length > 0 && h("ul", { class: "plain" }, strengths.map((t) => h("li", {}, t))),
      now.background && h("p", {}, now.background),
      note && h("p", { class: "small quiet" }, `Work hours are an estimate. ${note}`),
      missing.length > 0 && notice("bad", h("p", {}, h("b", {}, "Your CV does not say: "),
        missing.map((n) => labelOf(form, n)).join(", "), ". Please add it below.")),
      h("details", { open: missing.length > 0 }, h("summary", {}, "Check or correct the details"), form),
      searchForm(modes, angles, save)].filter(Boolean));
    step.querySelector("h2").focus({ preventScroll: true });
    step.scrollIntoView();
  });

  if (!profile) return [...parts, h("p", {}, "Fullride reads your CV and works out what you are good at. Then it searches the live web for funded ",
    "master's programmes that suit you and that you can really enter."), read, step,
  h("p", { class: "small" }, "No CV at hand? ", h("a", { href: "#/profile" }, "Fill in a form instead"), ".")];
  if (last && last.status !== "done") parts.push(notice("bad",
    h("p", {}, h("b", {}, "The last search did not finish. "), last.stop_reason),
    h("div", { class: "row" },
      h("button", { onclick: act(async () => { await api(`/runs/${last.id}/resume`, "POST"); route(); }) }, "Resume it"),
      h("a", { href: `#/results/${last.id}` }, "See what was found"))));
  step.append(describe(profile), h("a", { href: "#/profile" }, "Change details"), searchForm(modes, angles));
  if (last?.status === "done") step.append(h("a", { href: `#/results/${last.id}` }, `Last results, ${moment(last.finished)}`));
  return [...parts, profile.background ? h("details", {}, h("summary", {}, "Upload a newer CV"), read) : read, step];
}

function searchForm(modes, angles, before = async () => {}) {
  const options = Object.entries(modes).map(([id, m]) => h("label", { class: "mode" },
    h("input", { type: "radio", name: "mode", value: id, checked: id === "quick" }), h("b", {}, m.label),
    h("span", {}, m.angles.length === Object.keys(angles).length ? "All angles. Keeps looking until little new turns up."
      : `${m.angles.length} of ${Object.keys(angles).length} angles, one round. A first look, not the full picture.`),
    h("span", {}, `At most ${m.queries} searches, ${m.leads} scholarships read, ${m.catalogue_pages} catalogue pages, `,
      `${m.minutes} minutes and $${m.cost_usd.toFixed(2)} of usage.`)));
  const form = h("form", { onsubmit: (e) => e.preventDefault() },
    h("fieldset", {}, h("legend", {}, "How far to look"), h("div", { class: "modes" }, options)),
    h("p", { class: "small quiet" }, "The dollar figure is Claude Code's own estimate. With a Claude plan it counts towards your ",
      "plan's limits and is not a separate bill."),
    h("div", { class: "row" }, h("button", { class: "go", type: "submit", onclick: act(async () => {
      await before();
      await api("/runs", "POST", { mode: form.elements.mode.value });
      route();
    }) }, "Find my scholarships")));
  return form;
}

function progress(run) {
  const log = h("ol", { class: "log", reversed: true });
  const now = h("p", { role: "status", "aria-live": "polite" }, "Starting…");
  const box = h("section", {}, h("h2", {}, `Searching the live web (${run.mode} mode)`), h("div", { class: "bar" }), now,
    h("div", { class: "row" }, h("button", { onclick: act(async (b) => {
      b.textContent = "Stopping…";
      await api(`/runs/${run.id}/stop`, "POST");
      location.hash = `#/results/${run.id}`;
    }) }, "Stop and keep results"), h("a", { href: `#/results/${run.id}` }, "See results so far")),
    h("h3", {}, "What it has done"), log);
  let latest = "", waiting = false;
  live = new EventSource(`/api/runs/${run.id}/events`);
  live.onmessage = (message) => {
    const event = JSON.parse(message.data);
    log.prepend(h("li", {}, h("time", {}, clock(event.at)), h("span", {}, event.text)));
    latest = event.text;
    if (waiting) return;
    waiting = true; // at most one spoken line every 2 seconds, always the newest one
    setTimeout(() => { now.textContent = latest; waiting = false; }, 2000);
  };
  live.addEventListener("end", () => { live.close(); location.hash = `#/results/${run.id}`; });
  return box;
}

// ---------- results ----------

const filters = { fit: "", verdict: "", country: "" };
const FIT_WORD = { strong: "Strong fit", good: "Good fit", open: "You pick the programme", unclear: "Fit unclear", weak: "Weak fit" };

async function resultsScreen(id) {
  if (!id) {
    const { runs } = await api("/state");
    if (!runs.length) return [h("h1", {}, "No searches yet"), h("p", {}, "Results appear here after your first search."),
      h("a", { class: "button", href: "#/" }, "Go to search")];
    id = runs[0].id;
  }
  const { run, results, coverage, previous, not_found_this_time: gone } = await api(`/runs/${id}`);
  const read = results.filter((r) => r.verdict), unread = results.filter((r) => !r.verdict && r.error);
  const parts = [h("h1", {}, "Programmes that fit you"), h("p", { class: "quiet" },
    `Best personal fit first; what you cannot enter comes last. From the ${run.mode} search of ${moment(run.started)}. Dates and rules were read from the web then.`)];
  if (run.status === "running") parts.push(notice("", h("p", {}, "This search is still running. ", h("a", { href: "#/" }, "Watch it"))));
  else if (run.status !== "done") parts.push(notice("bad",
    h("p", {}, h("b", {}, run.status === "stopped" ? "You stopped this search." : "This search did not finish. "), run.status !== "stopped" && run.stop_reason,
      " What you see below was found before that."),
    h("button", { onclick: act(async () => { await api(`/runs/${run.id}/resume`, "POST"); location.hash = "#/"; }) }, "Resume")));
  const counts = coverage.verdicts;
  parts.push(h("p", {}, Object.entries(counts).map(([v, n]) => `${v}: ${n}`).join("   ·   ")));
  if (!counts.Match && counts.Check) parts.push(h("p", { class: "quiet" }, "Nothing is a full Match yet. A Match needs official words ",
    "about your own intake, and rounds more than a year away are usually not announced. Start with the Check results."));

  const countries = [...new Set(read.flatMap((r) => (r.country ?? "").split(/[,;]/).map((c) => c.trim()).filter(Boolean)))].sort();
  const list = h("ul", { class: "board" }), shown = h("p", { class: "quiet small", role: "status" });
  const pick = (name, label, options) => h("label", {}, h("span", { class: "small" }, label), h("select", {
    onchange: (e) => { filters[name] = e.target.value; draw(); } }, h("option", { value: "" }, "All"),
  options.map((o) => h("option", { value: o, selected: filters[name] === o }, FIT_WORD[o] ?? o))));
  const draw = () => {
    const visible = read.filter((r) => (!filters.fit || [r.fit, ...r.programmes].some((f) => f?.level === filters.fit)) && (!filters.verdict || r.verdict === filters.verdict)
      && (!filters.country || (r.country ?? "").includes(filters.country)));
    shown.textContent = `Showing ${visible.length} of ${read.length}.`;
    list.replaceChildren(...visible.map(resultRow));
  };
  if (!countries.includes(filters.country)) filters.country = "";
  if (read.length) {
    parts.push(h("div", { class: "filters" }, pick("fit", "Personal fit", Object.keys(FIT_WORD)), pick("verdict", "Verdict", Object.keys(counts)), pick("country", "Country", countries)), shown, list);
    draw();
  } else {
    parts.push(notice("", h("p", {}, run.status === "running" ? "Nothing has been read yet. The first results take a few minutes."
      : `No scholarship was read in this search. It ran ${plural(coverage.queries.length, "query", "queries")} and found `
      + `${plural(coverage.leads, "lead")}. The details are below.`)));
  }
  if (unread.length) parts.push(h("h2", {}, "Couldn't read"),
    h("p", {}, "These pages could not be read, so nothing is claimed about them. Open them yourself."),
    h("ul", { class: "plain" }, unread.map((r) => h("li", {}, h("a", { href: `#/lead/${r.id}` }, r.name), ". ", r.error, " ",
      r.url && link(r.url, "Open page")))));
  const waiting = results.filter((r) => !r.verdict && !r.error);
  if (waiting.length) parts.push(h("h2", {}, "Found but not read"),
    h("p", {}, "The search came across these and did not read them, because of its limits or because it stopped. Nothing is claimed about them."),
    h("details", {}, h("summary", {}, `Show ${plural(waiting.length, "name")}`), h("ul", { class: "plain" }, waiting.map((r) =>
      h("li", {}, h("a", { href: `#/lead/${r.id}` }, r.name), r.country && `. ${r.country}`)))));
  if (previous) parts.push(h("h2", {}, "Since the last search"), h("p", {}, `Compared with ${moment(previous.started)}: `,
    `${read.filter((r) => r.change === "New").length} new, ${read.filter((r) => r.change?.startsWith("Changed")).length} changed, `,
    `${gone.length} not found this time.`), gone.length > 0 && h("details", {}, h("summary", {}, "Not found this time"),
    h("p", {}, "They may still exist. This search did not come across them."), h("ul", { class: "plain" }, gone.map((n) => h("li", {}, n)))));
  return [...parts, coverageBlock(coverage)];
}

function resultRow(r) {
  return h("li", {}, h("div", { class: "when" }, r.round ? [h("b", {}, day(r.round.deadline)),
    r.round.projected && h("span", { class: "projected" }, "Projected"), h("span", {}, left(r.round.days_left))]
    : [h("b", {}, "No date"), h("span", {}, "not found")]),
  h("div", { class: "what" }, h("h3", {}, h("a", { href: `#/lead/${r.id}` }, r.name)),
    h("p", { class: "small" }, [r.country, r.money].filter(Boolean).join(". ")),
    r.fit && h("p", { class: "small" }, h("b", {}, `${FIT_WORD[r.fit.level]}. `), r.programmes.length
      ? ["For example: ", r.programmes.slice(0, 2).map((p) => `${p.name}, ${p.university} (${FIT_WORD[p.level].toLowerCase()})`).join("; "), "."] : r.fit.why),
    h("p", { class: "small quiet" }, r.change && h("span", { class: "change" }, `${r.change}. `), r.why, r.old_intake && " Its page describes an older intake.")),
  h("span", { class: `verdict v-${r.verdict}` }, r.verdict));
}

function coverageBlock(c) {
  return [h("h2", {}, "What was searched"),
    notice(c.incomplete ? "" : "good", h("p", {}, c.incomplete ? h("b", {}, "This search is incomplete. ") : "",
      "It covers only what is listed here. Scholarships it did not reach may exist.")),
    facts([["Why it stopped", c.why_stopped ?? "Still running"], ["Queries run", String(c.queries.length)], ["Leads found", String(c.leads)],
      ["Pages read", String(c.pages_read)], ["Pages that failed", String(c.pages_failed)], ["Scholarships not readable", String(c.leads_unread)],
      ["Leads not checked", String(c.leads_waiting)],
      ["Catalogues", c.catalogues.length ? h("ul", { class: "plain" }, c.catalogues.map((k) => h("li", {}, link(k.url, k.name),
        `: ${plural(k.pages, "page")}, ${plural(k.picked, "programme")} kept, ${k.end ?? "not finished"}`))) : "None found"],
      ["Usage", `${plural(c.usage.calls ?? 0, "AI call")} (${c.usage.failed ?? 0} failed), ${plural(c.usage.searches ?? 0, "web search", "web searches")}, `
        + `about $${(c.usage.cost_usd ?? 0).toFixed(2)}, ${c.minutes} minutes`]]),
    h("details", {}, h("summary", {}, "Angles and leads"), h("ul", { class: "plain" }, c.angles.map((a) => h("li", {}, `${a.name}: ${plural(a.leads, "lead")}`)),
      c.angles_skipped.map((a) => h("li", {}, `${a}: not searched in this mode`)))),
    h("details", {}, h("summary", {}, "Queries"), h("ul", { class: "plain" }, c.queries.map((q) => h("li", {}, q)))),
    c.failures.length > 0 && h("details", {}, h("summary", {}, `Problems (${c.failures.length})`), h("ul", { class: "plain" }, c.failures.map((f) => h("li", {}, f))))];
}

// ---------- one scholarship ----------

const fitPoints = (points) => h("ul", { class: "rules" }, points.map((p) => h("li", {}, h("span", { class: "state s-pass" }, "You"),
  h("div", {}, h("h3", {}, p.yours), quote(p)))));
const STATE_WORD = { pass: "Pass", fail: "Fail", unknown: "Unknown" };
const quote = (e) => h("blockquote", {}, `“${e.quote}”`, h("cite", {}, [e.intake && `About the ${e.intake} intake${e.old ? ", an older one" : ""}. `,
  e.official ? "Official page: " : "Not confirmed as official: "], link(e.url)));

async function leadScreen(id) {
  const lead = await api(`/leads/${id}`), r = lead.result;
  const again = h("button", { onclick: act(async (b) => {
    b.textContent = "Reading again, up to 5 minutes…";
    try { await api(`/leads/${id}/recheck`, "POST"); await route(); toast("Checked again just now."); } finally { b.textContent = "Re-check now"; }
  }) }, "Re-check now");
  const track = h("button", { disabled: lead.tracked, onclick: async (e) => {
    try { await api(`/leads/${id}/track`, "POST"); e.target.textContent = "Tracked"; e.target.disabled = true; toast("Added to Tracked."); }
    catch (error) { toast(error.message); }
  } }, lead.tracked ? "Tracked" : "Track this");
  const parts = [h("p", {}, h("a", { href: `#/results/${lead.run_id}` }, "Back to results")), h("h1", {}, lead.name),
    h("p", { class: "quiet" }, [lead.funder, lead.country].filter(Boolean).join(". "))];
  if (!r) return [...parts, lead.error ? notice("bad", h("p", {}, h("b", {}, "Couldn't read. "), lead.error))
    : notice("", h("p", {}, h("b", {}, "Not read yet. "), "The search found this but did not read it. Press Re-check now to read it.")),
    lead.url && h("p", {}, "Read it yourself: ", link(lead.url)), h("div", { class: "row" }, lead.url && again, track)];
  const round = r.round;
  parts.push(h("p", {}, h("span", { class: `verdict v-${r.verdict}` }, r.verdict), " ", r.why),
    h("div", { class: "nextstep" }, h("small", {}, "Do this next"), h("p", {}, r.next)),
    h("div", { class: "row" }, track, again, link(lead.url, "Open official page")),
    r.warnings.map((w) => notice("", h("p", {}, w))),
    r.old_intake && notice("", h("p", {}, "The pages describe an older intake. Rules and money may have changed.")),
    facts([["Money", r.money], ["First round", round ? `${day(round.deadline)}${round.projected ? " (Projected, not confirmed)" : ""}, ${left(round.days_left)}` : "No date found"],
      ["Opens", round?.opens && `${day(round.opens)}${round.projected ? " (Projected)" : ""}`],
      ["Studies start", round?.start && `${day(round.start)}${round.projected ? " (Projected)" : ""}`], ["Last checked", moment(r.checked)]]));
  if (r.conflicts.length) parts.push(h("h2", {}, "The pages disagree"), r.conflicts.map((c) => notice("bad", h("p", {}, h("b", {}, c.label)), c.evidence.map(quote))));
  if (r.fit) parts.push(h("h2", {}, "Does it suit you?"), h("p", {}, h("b", {}, `${FIT_WORD[r.fit.level]}. `), r.fit.why),
    r.fit.points.length > 0 && fitPoints(r.fit.points),
    r.fit.gap && h("p", {}, h("b", {}, "What may be missing: "), r.fit.gap),
    h("p", { class: "small quiet" }, "This is the AI's opinion about the content. It does not change the verdict."));
  if (r.programmes) parts.push(h("h2", {}, "Programmes you could choose"), r.programmes.length
    ? [h("p", {}, "Fullride read these programme pages. It did not check that this scholarship can be used for them, so ask the university first."),
      r.programmes.map((p) => h("section", { class: "track" }, h("h3", {}, link(p.url, p.name)), h("p", { class: "small quiet" }, p.university),
        h("p", {}, h("b", {}, `${FIT_WORD[p.level]}. `), p.why), p.gap && h("p", {}, h("b", {}, "What may be missing: "), p.gap),
        p.english ? quote(p.english) : h("p", { class: "small" }, "The pages we read do not say that it is taught in English."),
        h("details", {}, h("summary", {}, "Where it meets your profile"), fitPoints(p.points))))]
    : h("p", {}, "No programme that clearly fits you was found this time. Press Re-check now to look again."));
  parts.push(h("h2", {}, "Can you apply?"), h("ul", { class: "rules" }, r.rules.map((rule) => h("li", {},
    h("span", { class: `state s-${rule.status}` }, STATE_WORD[rule.status]),
    h("div", {}, h("h3", {}, rule.label), h("div", {}, rule.note), rule.evidence.map(quote))))));
  if (round) parts.push(h("h2", {}, "Steps and dates"), round.projected && h("p", {}, "These dates repeat the last known round. They are Projected, not confirmed."),
    h("ol", { class: "plain" }, [...(round.opens ? [{ name: "Applications open", date: round.opens }] : []), ...round.steps,
      { name: "Applications close", date: round.closes }, ...(round.start ? [{ name: "Studies start", date: round.start }] : [])]
      .map((s) => h("li", {}, `${day(s.date)}: ${s.name}`))));
  parts.push(h("h2", {}, "Documents"), r.documents.length ? h("ul", { class: "plain" }, r.documents.map((d) => h("li", {}, d.value, d.label && ` (${d.label})`)))
    : h("p", {}, "The pages we read do not list documents."),
  h("details", {}, h("summary", {}, "Pages read and claims thrown away"), h("ul", { class: "plain" }, lead.pages.map((p) => h("li", {}, link(p.url), p.error ? `. Couldn't read: ${p.error}` : `. Read ${moment(p.fetched)}`))),
    r.rejected.length ? [h("p", {}, "The AI also made these claims. They were dropped because the page does not prove them."),
      h("ul", { class: "plain" }, r.rejected.map((c) => h("li", {}, `${c.field.replaceAll("_", " ")}: ${c.value}. ${c.why}`)))] : h("p", {}, "No claims were thrown away.")));
  return parts;
}

// ---------- tracked ----------

async function trackedScreen() {
  const { items, statuses } = await api("/tracked");
  if (!items.length) return [h("h1", {}, "Tracked"), h("p", {}, "Nothing here yet. Open a result and press Track this to keep its date, your next step and your notes.")];
  return [h("h1", {}, "Tracked"), h("p", {}, "Fullride never applies for you. This is your own list."),
    h("div", { class: "row" }, h("a", { class: "button", href: "/api/calendar.ics", download: "fullride.ics" }, "Export dates to calendar")),
    items.map((item) => {
      const path = `/tracked/${encodeURIComponent(item.key)}`;
      const form = h("form", { class: "track", onsubmit: (e) => e.preventDefault() },
        h("h3", {}, h("a", { href: `#/lead/${item.lead_id}` }, item.name)),
        h("p", { class: "small quiet" }, [item.country, item.date && `${day(item.date)}${item.projected ? " (Projected, not confirmed)" : ""}`].filter(Boolean).join(". ")),
        h("div", { class: "pair" },
          field("Status", h("select", { name: "status" }, statuses.map((s) => h("option", { value: s, selected: s === item.status }, s)))),
          field("Date", h("input", { type: "date", name: "date", value: item.date ?? "" }))),
        field("Next action", h("input", { name: "next_action", maxlength: 300, value: item.next_action })),
        field("Notes", h("textarea", { name: "notes", maxlength: 5000, value: item.notes })),
        h("div", { class: "row" }, h("button", { onclick: act(async () => {
          const data = Object.fromEntries(new FormData(form));
          await api(path, "PUT", { ...data, date: data.date || null });
          await route();
          toast("Saved.");
        }) }, "Save"), h("button", { type: "button", onclick: act(async () => {
          if (!confirm(`Stop tracking “${item.name}”? Your notes for it will be deleted.`)) return;
          await api(path, "DELETE");
          route();
        }) }, "Stop tracking")));
      return form;
    })];
}

// ---------- profile ----------

const field = (label, input, hint) => h("label", { class: "field" }, h("span", {}, label), hint && h("small", {}, hint), input);

const NEW_PROFILE = { masters_only: true, full_funding_only: true, english_only: true };
const labelOf = (form, name) => form.elements[name]?.closest("label")?.querySelector("span")?.textContent ?? name;

function cvBox(done) {
  const text = h("textarea", { name: "cv", rows: 8 }), told = h("div", { role: "status" });
  const file = h("input", { type: "file", accept: ".pdf,.txt", onchange: async () => {
    if (!file.files[0]) return;
    told.replaceChildren("Reading the file…");
    try {
      text.value = (await api("/cv/text", "POST", file.files[0])).text;
      told.replaceChildren(h("p", {}, "Your CV is ready. The text below is what Claude will see."));
    } catch (error) { told.replaceChildren(notice("bad", h("p", {}, error.message))); }
  } });
  return h("section", {}, field("Your CV", file, "PDF or text file. It is opened on this computer and not kept"), told,
    field("CV text", text, "Or paste it here. Email, phone, links, birth date and a name on the first line are taken out. "
      + "Delete anything else you do not want to send"),
    h("div", { class: "row" }, h("button", { class: "go", onclick: act(async (b) => {
      if (text.value.trim().length < 100) throw new Error("Choose your CV file or paste its text first.");
      b.textContent = "Analysing, about half a minute…";
      try { done(await api("/cv/read", "POST", { text: text.value })); } finally { b.textContent = "Analyse my CV"; }
    }) }, "Analyse my CV")));
}

async function profileScreen() {
  const { profile } = await api("/state"), { form, save } = profileForm(profile ?? NEW_PROFILE);
  form.append(h("div", { class: "row" }, h("button", { class: "go", onclick: act(async () => {
    await save();
    toast("Profile saved.");
    location.hash = "#/";
  }) }, "Save profile")));
  return [h("h1", {}, "Profile"), h("p", {}, "Fullride fills this in from your CV. ", h("a", { href: "#/" }, "Upload a CV"),
    " or change it by hand."), form];
}

function profileForm(p) {
  const text = (name, label, hint, props) => field(label, h("input", { name, value: p[name] ?? "", autocomplete: "off", ...props }), hint);
  const number = (name, label, hint) => text(name, label, hint, { type: "number", step: "any", min: 0, inputmode: "decimal" });
  const list = (name, label, hint, props) => field(label, h("input", { name, value: (p[name] ?? []).join(", "), autocomplete: "off", ...props }), hint);
  const tick = (name, label) => h("label", { class: "tick" }, h("input", { type: "checkbox", name, checked: p[name] }), label);
  const problem = h("div", { role: "alert" });
  const form = h("form", { novalidate: true, onsubmit: (e) => e.preventDefault() },
    h("h2", {}, "Needed"), h("div", { class: "pair" }, text("graduation_date", "Expected graduation date", null, { type: "date", required: true }),
      list("fields", "Fields of interest", "Separate with commas", { required: true })),
    h("h2", {}, "About you"), h("p", { class: "quiet" }, "You can leave anything below empty. Results then say which field would settle an open question."),
    h("div", { class: "pair" }, text("nationality", "Nationality", "The country, for example Kenya"),
      text("birth_date", "Birth date", "Only used on this computer, never sent to the AI", { type: "date" }),
      field("Countries you lived in", h("input", { name: "lived", value: (p.lived ?? []).map((s) => `${s.country} ${s.months}`).join(", ") }), "Country and months, for example: Chile 6, Peru 12")),
    h("h2", {}, "Studies"), h("div", { class: "pair" }, text("degree", "Degree"), text("university", "University", "Not sent during a search"), text("degree_country", "Country where the degree is issued"),
      number("grade", "Grade"), number("grade_scale", "Best possible grade on that scale", "For example 4 or 10"), number("class_rank_percent", "Class rank", "Top how many percent, for example 10"),
      text("english_test", "English test", "For example IELTS"), number("english_score", "English score"), number("work_hours", "Full-time work hours before graduation", "One year is about 1,920 hours. Write 0 if none")),
    h("h2", {}, "What you bring"), field("Background", h("textarea", { name: "background", rows: 9, maxlength: 4000, value: p.background ?? "" }),
      "Skills, projects, courses and interests. Programmes are matched to this, so say what you want to do next. Sent to Claude during a search"),
    h("h2", {}, "What to look for"), tick("masters_only", "Master's only"), tick("full_funding_only", "Tuition and living costs paid for the whole degree. A small or symbolic fee is fine"), tick("english_only", "Taught in English only"),
    h("div", { class: "pair" }, list("preferred_countries", "Preferred countries", "Separate with commas"), list("excluded_countries", "Excluded countries", "Separate with commas")),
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
  const [, name = "", id] = location.hash.split("/");
  for (const a of document.querySelectorAll(".band nav a")) {
    const here = a.getAttribute("href") === `#/${name === "lead" ? "results" : name}`;
    here ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  }
  let parts;
  try { parts = await (SCREENS[name] ?? searchScreen)(id); } catch (error) {
    parts = [h("h1", {}, "That did not work"), notice("bad", h("p", {}, error.message)), h("button", { onclick: () => route() }, "Try again")];
  }
  if (mine !== visit) return; // the user already went somewhere else
  main.replaceChildren(...parts.flat(Infinity).filter(Boolean));
  document.title = `${main.querySelector("h1")?.textContent ?? "Search"} · Fullride`;
}

window.addEventListener("hashchange", async () => {
  if (!location.hash.startsWith("#/")) return; // the skip link
  await route();
  window.scrollTo(0, 0);
  main.focus({ preventScroll: true });
});
route();
