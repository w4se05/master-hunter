import { act, api, day, deadline, empty, FIT_WORD, fitness, funding, h, head, link, MEANING, moment, money, nav, notice, NO_LIST, openOf, pairs, plural, question, say, shut, trackButton, verdict } from "../ui.js";

const filters = { text: "", verdict: "", fit: "", country: "", sort: "" }; // kept while the user moves between screens
const picked = new Map(); // id to name, for the comparison
const MOST = 4;
const ORDER = ["Match", "Check", "Later", "No"];
const SORTS = { "": ["Best fit", () => 0], verdict: ["Eligibility", (a, b) => ORDER.indexOf(a.verdict) - ORDER.indexOf(b.verdict)],
  deadline: ["Deadline", (a, b) => (a.round?.deadline ?? "9999").localeCompare(b.round?.deadline ?? "9999")] };

const countriesOf = (r) => (r.country ?? "").split(/[,;]/).map((c) => c.trim()).filter(Boolean);
const words = (r) => [r.name, r.funder, r.country, r.fit?.why, ...r.programmes.flatMap((p) => [p.name, p.university])].join(" ").toLowerCase();

export async function resultsScreen(id) {
  const { runs } = await api("/state");
  if (!runs.length) return [empty("No results yet", "Give Fullride your CV and start a search. Every programme it reads is judged here, with its reasons.", "#/", "Start with your CV")];
  const { run, results, coverage, previous, not_found_this_time: gone } = await api(`/runs/${id ?? runs[0].id}`);
  const read = results.filter((r) => r.verdict), unread = results.filter((r) => !r.verdict && r.error), waiting = results.filter((r) => !r.verdict && !r.error);
  const past = runs.length > 1 && h("label", { class: "inline" }, h("span", {}, "Search"), h("select", { onchange: (e) => { location.hash = `#/results/${e.target.value}`; } },
    runs.map((r) => h("option", { value: r.id, selected: r.id === run.id }, `${moment(r.started)}, ${r.mode}`))));
  const parts = [head("Results", [`${plural(coverage.leads, "programme")} found, ${read.length} judged against your profile. `, !past && `Searched ${moment(run.started)}, ${run.mode}.`], past)];

  if (run.status === "running") parts.push(notice("", h("p", {}, "This search is still running. ", h("a", { href: "#/" }, "Watch it"))));
  else if (run.status !== "done") parts.push(notice("bad",
    h("p", {}, h("b", {}, run.status === "stopped" ? "You stopped this search." : "This search did not finish. "), run.status !== "stopped" && run.stop_reason, " What you see below was found before that."),
    h("div", { class: "row" }, h("button", { onclick: act(async () => { await api(`/runs/${run.id}/resume`, "POST"); location.hash = "#/"; }) }, "Resume"))));

  if (read.length) parts.push(ledger(read, coverage.verdicts));
  else parts.push(notice("", h("p", {}, run.status === "running" ? "Nothing has been read yet. The first results take a few minutes."
    : `No scholarship was read in this search. It ran ${plural(coverage.queries.length, "query", "queries")} and found ${plural(coverage.leads, "lead")}. The details are below.`)));

  const after = [];
  if (previous) after.push(h("section", {}, h("h2", {}, "Since the last search"), h("p", {}, `Compared with ${moment(previous.started)}: ${read.filter((r) => r.change === "New").length} new, `
    + `${read.filter((r) => r.change?.startsWith("Changed")).length} changed, ${gone.length} not found this time.`), gone.length > 0 && shut("Not found this time",
    h("p", {}, "They may still exist. This search did not come across them."), h("ul", { class: "plain" }, gone.map((n) => h("li", {}, n))))));
  if (unread.length || waiting.length) after.push(h("section", {}, h("h2", {}, "Found, but not judged"), h("p", {}, "Nothing is claimed about these. Open them yourself if a name looks right."),
    unread.length > 0 && shut(`Page could not be read (${unread.length})`, h("ul", { class: "plain" }, unread.map((r) => h("li", {}, h("a", { href: `#/lead/${r.id}` }, r.name), ". ", r.error, " ", r.url && link(r.url, "Open page"))))),
    waiting.length > 0 && shut(`No room left in this search (${waiting.length})`, h("ul", { class: "plain" }, waiting.map((r) => h("li", {}, h("a", { href: `#/lead/${r.id}` }, r.name), r.country && `. ${r.country}`))))));
  return [...parts, h("div", { class: "after" }, after, searched(coverage))];
}

function ledger(read, counts) {
  const countries = [...new Set(read.flatMap(countriesOf))].sort();
  if (!countries.includes(filters.country)) filters.country = "";
  if (!counts[filters.verdict]) filters.verdict = "";
  const lines = new Map(read.map((r) => [r, entry(r, () => bar())])); // built once, so an open row stays open while filters change
  const table = h("table", { class: "ledger", role: "table" }, h("caption", { class: "hidden" }, "Programmes, with eligibility and academic fit judged separately"),
    h("thead", { role: "rowgroup" }, h("tr", { role: "row" }, ["Eligibility", "Programme", "Academic fit", "Deadline", "Funding", "Still open", ""].map((name) =>
      h("th", { scope: "col", role: "columnheader" }, name || h("span", { class: "hidden" }, "Actions"))))));
  const told = h("p", { class: "told", role: "status" }), means = h("p", { class: "soft small means" }), rest = h("div", {});
  const tabs = [["", "All", read.length], ...ORDER.map((v) => [v, v, counts[v]])].map(([value, name, n]) =>
    h("button", { value, disabled: !n, onclick: () => { filters.verdict = value; draw(); } }, value ? verdict(value) : name, h("span", { class: "n" }, n)));
  const pick = (name, label, options) => h("label", { class: "inline" }, h("span", {}, label), h("select", { onchange: (e) => { filters[name] = e.target.value; draw(); } },
    options.map(([value, text]) => h("option", { value, selected: filters[name] === value }, text))));
  const find = h("input", { type: "search", class: "find", "aria-label": "Find in these results", placeholder: "Subject or university", value: filters.text, oninput: () => { filters.text = find.value; draw(); } });
  const bodies = (list) => list.map((r) => lines.get(r));
  let outOpen = false;
  const draw = () => {
    tabs.forEach((t) => t.setAttribute("aria-pressed", String(t.value === filters.verdict)));
    means.textContent = MEANING[filters.verdict] ?? (counts.Match || !counts.Check ? "" : "No full Match yet. That needs official words about your own intake, and rounds more than a year away "
      + "are usually not announced. Start with Check: nothing speaks against you there.");
    const asked = filters.text.toLowerCase().split(/\s+/).filter(Boolean);
    const seen = read.filter((r) => (!filters.verdict || r.verdict === filters.verdict) && (!filters.country || countriesOf(r).includes(filters.country))
      && (!filters.fit || [r.fit, ...r.programmes].some((f) => f?.level === filters.fit)) && asked.every((w) => words(r).includes(w))).sort(SORTS[filters.sort][1]);
    const out = filters.verdict ? [] : seen.filter((r) => r.verdict === "No"), top = seen.filter((r) => !out.includes(r));
    told.textContent = seen.length === read.length ? "" : `${seen.length} of ${read.length} shown`;
    table.querySelectorAll("tbody").forEach((b) => b.remove());
    table.append(...bodies(top));
    table.hidden = !top.length;
    rest.replaceChildren(...[!seen.length && h("div", { class: "nothing" }, h("p", {}, "Nothing fits these filters."), h("button", { onclick: () => { Object.assign(filters, { text: "", verdict: "", fit: "", country: "" }); nav.reload(); } }, "Show everything")),
      out.length > 0 && h("details", { class: "ruled", open: outOpen, ontoggle: (e) => { outOpen = e.target.open; } }, h("summary", {}, `Ruled out for you (${out.length})`), h("table", { class: "ledger", role: "table", "aria-label": "Ruled out for you" }, bodies(out)))].filter(Boolean));
  };
  const compare = h("div", { class: "compare-bar", role: "region", "aria-label": "Comparison" });
  const bar = () => {
    compare.hidden = !picked.size;
    compare.replaceChildren(h("p", {}, h("b", {}, picked.size === 1 ? "1 picked." : `${picked.size} picked.`), picked.size < 2 ? " Pick one more to compare." : picked.size >= MOST ? " That is the most that fits." : ""),
      picked.size > 1 ? h("a", { class: "button go", href: `#/compare/${[...picked.keys()].join(",")}` }, "Compare side by side") : "",
      h("button", { class: "text", onclick: () => { picked.clear(); table.parentElement.querySelectorAll(".pick").forEach((box) => { box.checked = false; box.disabled = false; }); bar(); } }, "Clear"));
    document.querySelectorAll(".pick").forEach((box) => { box.disabled = picked.size >= MOST && !box.checked; });
  };
  for (const id of [...picked.keys()]) if (!read.some((r) => r.id === id)) picked.delete(id); // picked in another search
  draw();
  bar();
  return h("section", { class: "results", "aria-label": "Judged programmes" }, h("div", { class: "tools" }, h("div", { class: "tabs", role: "group", "aria-label": "Eligibility" }, tabs), find,
    pick("fit", "Fit", [["", "Any"], ...Object.entries(FIT_WORD)]), countries.length > 1 && pick("country", "Country", [["", "Any"], ...countries.map((c) => [c, c])]),
    pick("sort", "Sort", Object.entries(SORTS).map(([value, [text]]) => [value, text]))), means, told, table, rest, compare);
}

function entry(r, changed) { // one programme: a line to scan, and a part that opens below it
  const open = openOf(r.why), matches = new Set((r.fit?.points ?? []).map((p) => p.yours)).size, id = `more-${r.id}`;
  const more = h("td", { colspan: 7, role: "cell" }), below = h("tr", { class: "more", id, role: "row", hidden: true }, more);
  const toggle = h("button", { class: "toggle", "aria-expanded": "false", "aria-controls": id, "aria-label": `Reasons for ${r.name}`, onclick: async () => {
    below.hidden = !below.hidden;
    toggle.setAttribute("aria-expanded", String(!below.hidden));
    if (below.hidden || more.childNodes.length) return;
    more.append(h("p", { class: "soft" }, "Loading the reasons…"));
    try { more.replaceChildren(reasons(await api(`/leads/${r.id}`))); } catch (error) { more.replaceChildren(h("p", { class: "problem", role: "alert" }, error.message)); }
  } }, "Why");
  const box = h("input", { type: "checkbox", class: "pick", checked: picked.has(r.id), "aria-label": `Pick ${r.name} for the comparison`, onchange: () => { box.checked ? picked.set(r.id, r.name) : picked.delete(r.id); changed(); } });
  const cell = (name, ...inside) => h("td", { class: `c-${name}`, role: "cell" }, inside);
  return h("tbody", { role: "rowgroup" }, h("tr", { role: "row" },
    cell("verdict", verdict(r.verdict), r.change && h("span", { class: "sub change" }, r.change)),
    h("th", { scope: "row", class: "c-name", role: "rowheader" }, h("a", { href: `#/lead/${r.id}` }, r.name), h("span", { class: "sub" }, [r.funder, r.country].filter(Boolean).join(" · ")),
      r.programmes.slice(0, 2).map((p) => h("span", { class: "choice" }, h("b", {}, p.name), ` ${p.university}`))),
    cell("fit", r.fit ? [fitness(r.programmes[0]?.level ?? r.fit.level), h("span", { class: "sub why" }, r.programmes.length ? `Best of ${plural(r.programmes.length, "programme")} you could choose`
      : r.fit.why.split(/(?<=[.!?])\s/)[0])] : h("span", { class: "none" }, r.verdict === "No" ? "Not judged" : "No opinion saved")),
    cell("deadline", deadline(r.round)), cell("money", money(r.money)),
    cell("open", r.verdict === "Later" && r.round ? h("span", {}, `Your first round closes ${day(r.round.deadline)}`) : r.verdict === "Match" ? h("span", { class: "none" }, "Nothing") : open.length ? [h("span", {}, open[0]), open.length > 1 && h("span", { class: "sub" }, `and ${plural(open.length - 1, "more question")}`)]
      : h("span", {}, say(r.why)), r.old_intake && h("span", { class: "sub guess" }, "Page describes an older intake")),
    cell("act", h("label", { class: "tick" }, box, "Compare"), toggle)), below);
}

function reasons(lead) { // what opens below a line: open questions, the overlap with the CV, and the next step
  const r = lead.result, open = r.rules.filter((x) => x.status !== "pass" && !x.note.startsWith(NO_LIST)), unlisted = r.rules.some((x) => x.note.startsWith(NO_LIST));
  return h("div", { class: "reasons" },
    h("section", {}, h("h2", {}, "Next step"), h("p", { class: "next" }, say(r.next)), h("div", { class: "row" }, trackButton(lead), h("a", { class: "button", href: `#/lead/${lead.id}` }, "Open full record"), link(lead.url, "Official page"))),
    h("section", {}, h("h2", {}, r.verdict === "No" ? "What rules you out" : "Still open"), open.length || unlisted ? h("dl", { class: "asks" }, open.map((x) => h("div", {}, h("dt", {}, x.status === "fail" ? x.label : question(x.label)), h("dd", {}, say(x.note)))),
      unlisted && h("div", {}, h("dt", {}, "The full list of requirements"), h("dd", {}, "It was not found, so there may be rules nobody checked."))) : h("p", {}, `All ${r.rules.length} rules pass on official pages.`)),
    r.fit && h("section", {}, h("h2", {}, "Academic fit"), h("p", {}, r.fit.why), r.fit.points.length > 0 && pairs(r.fit.points.slice(0, 2))));
}

// ---------- side by side ----------

export async function compareScreen(ids = "") {
  const leads = (await Promise.all(ids.split(",").filter((id) => /^\d+$/.test(id)).slice(0, MOST).map((id) => api(`/leads/${id}`)))).filter((l) => l.result);
  if (leads.length < 2) return [empty("Nothing to compare yet", "Pick two or more programmes in your results. Their rules, dates and money are then set side by side.", "#/results", "Go to results")];
  const rules = new Map(leads.flatMap((l) => l.result.rules.map((r) => [r.id, r.label])));
  const line = (name, make, look = "") => h("tr", { class: look }, h("th", { scope: "row" }, name), leads.map((l) => h("td", {}, make(l.result, l))));
  const WORD = { pass: "Pass", unknown: "Open", fail: "Fails" };
  return [h("a", { class: "back", href: `#/results/${leads[0].run_id}` }, "Results"), head(`Comparing ${leads.length} programmes`),
    h("div", { class: "scroll", tabindex: 0, role: "region", "aria-label": "Comparison table" }, h("table", { class: "compare" },
      h("thead", {}, h("tr", {}, h("td", {}), leads.map((l) => h("th", { scope: "col" }, h("a", { href: `#/lead/${l.id}` }, l.name), h("span", { class: "sub" }, [l.funder, l.country].filter(Boolean).join(" · ")))))),
      h("tbody", {}, line("Eligibility", (r) => verdict(r.verdict)), line("Academic fit", (r) => r.fit ? fitness(r.programmes?.[0]?.level ?? r.fit.level) : h("span", { class: "none" }, "Not judged")),
        line("Deadline", (r) => deadline(r.round)), line("Applications open", (r) => r.round?.opens ? day(r.round.opens) : h("span", { class: "none" }, "No date found")), line("Studies start", (r) => r.round?.start ? day(r.round.start) : h("span", { class: "none" }, "No date found")),
        line("Tuition", (r) => funding(r.money).tuition ?? h("span", { class: "guess" }, "Not confirmed")), line("Living costs", (r) => funding(r.money).living ?? h("span", { class: "guess" }, "Not confirmed")),
        line("Next step", (r) => say(r.next))),
      h("tbody", {}, h("tr", { class: "group" }, h("th", { colspan: leads.length + 1, scope: "colgroup" }, "Requirements")), [...rules].map(([id, label]) => line(label, (r) => {
        const rule = r.rules.find((x) => x.id === id);
        return rule ? [h("span", { class: `state s-${rule.status}` }, WORD[rule.status]), h("span", { class: "sub" }, say(rule.note))] : h("span", { class: "none" }, "Not a rule here");
      }))),
      h("tbody", {}, line("Documents", (r) => r.documents.length ? r.documents.map((d) => d.value).join(", ") : h("span", { class: "none" }, "Not listed")), line("Keep it", (r, l) => h("div", { class: "row" }, trackButton(l)), "last"))))];
}

// ---------- what was searched ----------

function searched(c) {
  const usage = `${plural(c.usage.calls ?? 0, "AI call")} (${c.usage.failed ?? 0} failed), ${plural(c.usage.searches ?? 0, "web search", "web searches")}, `
    + `${c.usage.tokens ? `${c.usage.tokens.toLocaleString("en-GB")} tokens` : `about $${(c.usage.cost_usd ?? 0).toFixed(2)}`}, ${c.minutes} minutes`;
  return h("section", {}, h("h2", {}, "What was searched"), h("p", {}, c.incomplete && h("b", {}, "This search is incomplete. "),
    `It ran ${plural(c.queries.length, "query", "queries")}, found ${plural(c.leads, "lead")} and read ${plural(c.pages_read, "page")}. Programmes it did not reach may exist.`),
  shut("Search record", h("dl", { class: "facts" }, [["Why it stopped", c.why_stopped ?? "Still running"], ["Not reached", `${plural(c.pages_failed, "page")} failed, ${plural(c.leads_unread, "programme")} not readable, ${c.leads_waiting} not judged`],
    ["Usage", usage],
    ["Where it looked", h("ul", { class: "plain" }, c.angles.map((a) => h("li", {}, `${yours(a.name)}: ${plural(a.leads, "lead")}`)), c.angles_skipped.map((a) => h("li", { class: "soft" }, `${yours(a)}: not in this mode`)))],
    ["Catalogues", c.catalogues.length ? h("ul", { class: "plain" }, c.catalogues.map((k) => h("li", {}, link(k.url, k.name), `: ${plural(k.pages, "page")}, ${plural(k.picked, "programme")} kept, ${k.end ?? "not finished"}`))) : "None found"],
    ["Queries", c.queries.length ? h("ul", { class: "plain" }, c.queries.map((q) => h("li", {}, q))) : "None"]].map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v))))),
  c.failures.length > 0 && shut(`Problems (${c.failures.length})`, h("ul", { class: "plain" }, c.failures.map((f) => h("li", {}, f)))));
}
export const yours = (angle) => angle.replace("the user's", "your");
