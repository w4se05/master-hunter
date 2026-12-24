import { act, ai, api, arcade, clock, day, facts, fitness, h, head, MEANING, moment, nav, notice, part, plural, shut, verdict } from "../ui.js";
import { answered, cvBox, input, labelOf, NEW_PROFILE, saver, SETTLES, starters, ticks } from "../forms.js";
import { yours } from "./results.js";

let live = null, timer; // the open progress stream and its counters
export const quiet = () => { live?.close(); clearInterval(timer); };

const describe = (p) => facts([["Degree", p.degree], ["Graduating", p.graduation_date && day(p.graduation_date)], ["Nationality", p.nationality], ["Fields", (p.fields ?? []).join(", ")],
  ["Grade", p.grade && `${p.grade}${p.grade_scale ? ` of ${p.grade_scale}` : ""}`], ["Class rank", p.class_rank_percent && `Top ${p.class_rank_percent}%`], ["English", p.english_score && `${p.english_test ?? ""} ${p.english_score}`],
  ["Work", p.work_hours != null && `${Number(p.work_hours).toLocaleString("en-GB")} hours`], ["Lived in", (p.lived ?? []).map((s) => `${s.country}, ${plural(s.months, "month")}`).join("; ")]], "two");
const steps = (at) => h("ol", { class: "steps", "aria-label": "Steps" }, ["Your CV", "What it says", "Search"].map((name, i) => h("li", { "aria-current": i === at && "step" }, name)));

export async function searchScreen() {
  const { profile, modes, angles, runs } = await api("/state"), last = runs[0];
  if (last?.status === "running") return [progress(last)];
  const view = h("div", {}), alarm = ai.problem && notice("bad", h("p", {}, h("b", {}, "Searching cannot work yet. "), ai.problem));
  const analysed = (found) => {
    view.className = "";
    view.replaceChildren(...analysis(found, profile, modes, angles));
    document.title = "What your CV says · Fullride";
    window.scrollTo(0, 0);
    view.querySelector("h1").focus();
  };
  if (!profile) {
    view.className = "opening";
    view.append(...opening(alarm, analysed));
    return [view];
  }
  const form = h("form", { class: "record", onsubmit: (e) => e.preventDefault() }, part("Looking for", "The subjects and places it searches. Changes are saved to your profile.",
    h("div", { class: "fields" }, input("fields", profile), input("preferred_countries", profile), input("excluded_countries", profile), h("div", { class: "wide" }, ticks(profile)))));
  const save = saver(form, profile), open = SETTLES.filter((n) => !answered(profile, n));
  view.append(head("New search", last?.status === "done" && [`Last search finished ${moment(last.finished)}. `, h("a", { href: `#/results/${last.id}` }, "Open its results")]),
    ...[alarm, last && last.status !== "done" && notice("bad", h("p", {}, h("b", {}, "The last search did not finish. "), last.stop_reason),
      h("div", { class: "row" }, h("button", { onclick: act(async () => { await api(`/runs/${last.id}/resume`, "POST"); nav.reload(); }) }, "Resume it"), h("a", { href: `#/results/${last.id}` }, "See what was found")))].filter(Boolean),
    form, h("div", { class: "record" }, part("Compared with", profile.background ? "Every programme is held against this record." : "Without a CV, Fullride only knows your field.",
      describe(profile), h("p", { class: "small" }, open.length > 0 && `Not answered: ${open.map((n) => labelOf(n).toLowerCase()).join(", ")}. `, h("a", { href: "#/profile" }, "Edit profile")), cvBox(analysed, true)),
    plan(modes, angles, save)));
  return [view];
}

// ---------- the first page a new user sees ----------

function opening(alarm, analysed) {
  return [h("section", { class: "cover" }, h("h1", {}, "Which funded master’s can you actually enter?"),
    h("p", {}, "Fullride reads your CV, searches the live web for programmes that pay tuition and living costs, and holds every admission rule against you, in the words of the page it came from."), arcade(9)),
  h("section", { class: "desk" }, alarm, steps(0), h("h2", {}, "Start with your CV"), cvBox(analysed), h("p", { class: "small" }, "No CV at hand? ", h("a", { href: "#/profile" }, "Answer by hand instead"), "."),
    facts([["Sent once", `The CV text, after you have seen it, to ${ai.name}.`], ["When you search", "Your nationality, degree and its country, graduation year, fields, country wishes, work hours and background."], ["Never sent", "Your birth date and your university. The CV file is not kept."]])),
  h("section", { class: "method" }, h("header", {}, h("h2", {}, "Two questions, never mixed"), h("p", {}, "A programme can suit you perfectly and still be closed to you. So each result carries two separate judgements.")),
    h("div", {}, h("h3", {}, "Can you apply?"), h("p", {}, "The AI finds each rule and quotes it. Ordinary code, not the AI, then reaches the verdict."), h("dl", { class: "key" }, Object.entries(MEANING).map(([v, text]) => h("div", {}, h("dt", {}, verdict(v)), h("dd", {}, text))))),
    h("div", {}, h("h3", {}, "Does it suit you?"), h("p", {}, "The AI compares what you have done with what the programme teaches. An opinion, and marked as one."),
      h("dl", { class: "key" }, [["strong", "At least two clear overlaps with your CV."], ["good", "The content suits you."], ["weak", "Little in common."], ["open", "One scholarship, many programmes. Fullride suggests some."]].map(([l, text]) => h("div", {}, h("dt", {}, fitness(l)), h("dd", {}, text)))))),
  h("section", { class: "method" }, h("header", {}, h("h2", {}, "Nothing without a source"), h("p", {}, "This is how one rule reads. The example is made up.")),
    h("div", { class: "specimen" }, h("div", {}, h("h3", {}, h("span", { class: "state s-pass" }, "Pass"), "Degree finished in time"), h("p", {}, "You graduate 30 Jun 2027; the degree is needed by 1 Sept 2027."),
      h("blockquote", {}, h("p", {}, "“The bachelor's degree must be completed before the start of the programme.”"), h("cite", {}, "Official page, about the 2027 intake")))),
    h("div", { class: "promise" }, h("p", {}, "The quote is checked against the saved page. A claim the page does not prove is thrown away."), h("p", {}, "Fullride runs on this computer. It has no account and no tracking, and it never applies for you."))),
  ];
}

// ---------- what the CV says ----------

function analysis({ strengths = [], work_note: note, ...values }, profile, modes, angles) {
  const now = { ...NEW_PROFILE, ...profile, ...values }, form = h("form", { class: "record", novalidate: true, onsubmit: (e) => e.preventDefault() });
  const missing = SETTLES.filter((n) => !answered(now, n)), needed = missing.filter((n) => ["graduation_date", "fields"].includes(n)), rest = ["degree", "university", "degree_country", ...SETTLES, "background"].filter((n) => !missing.includes(n));
  form.append(part("Strongest points", "From your CV. Check that each one is true.", h("ul", { class: "strengths" }, strengths.map((t) => h("li", {}, t)))),
    part("The record", note ? `Work hours are an estimate. ${note}` : "What programmes are checked against.", describe(now), shut("Correct something", h("div", { class: "fields" }, rest.map((n) => input(n, now))), starters())),
    ...(missing.length ? [part("Questions your CV leaves open", needed.length ? "The ones marked needed must be answered. The others can wait, and each says what it settles." : "All optional. An unanswered one can leave a result at Check.",
      needed.length > 0 && notice("bad", h("p", {}, h("b", {}, "Needed to start: "), needed.map((n) => labelOf(n).toLowerCase()).join(", "), ".")), h("div", { class: "fields asking" }, missing.map((n) => input(n, now))))] : []),
    part("Looking for", "Anything that breaks one of these is marked No.", h("div", { class: "fields" }, h("div", { class: "wide" }, ticks(now)), input("preferred_countries", now), input("excluded_countries", now))));
  const save = saver(form, now);
  return [steps(1), head("What your CV says", "Nothing is saved until you start the search.", h("button", { onclick: () => nav.reload() }, "Use another CV")), form, h("div", { class: "record" }, plan(modes, angles, save))];
}

// ---------- how far to look ----------

function plan(modes, angles, save) {
  const list = Object.entries(modes), used = (m, id) => m.angles.includes(Number(id));
  const row = (name, make) => h("tr", {}, h("th", { scope: "row" }, name), list.map(([id, m]) => h("td", {}, make(m, id))));
  const form = h("form", { onsubmit: (e) => e.preventDefault() }, h("table", { class: "plan" }, h("caption", { class: "hidden" }, "What each search depth covers"),
    h("thead", {}, h("tr", {}, h("td", {}), list.map(([id, m]) => h("th", { scope: "col" }, h("label", { class: "tick" }, h("input", { type: "radio", name: "mode", value: id, checked: id === "quick" }), h("span", {}, m.label)))))),
    h("tbody", {}, row("In short", (m) => m.angles.length === Object.keys(angles).length ? "Looks everywhere, until little new turns up." : "A first look, not the full picture."), row("Programmes read", (m) => `Up to ${m.leads}`), row("Longest it can take", (m) => `${m.minutes} minutes`),
      row("Most it can use", (m) => ai.claude ? `$${m.cost_usd.toFixed(2)}` : `${m.tokens / 1e6} million tokens`), Object.entries(angles).map(([id, name]) => row(yours(name), (m) => used(m, id) ? "Yes" : h("span", { class: "none" }, "No"))))),
  h("p", { class: "soft small" }, ai.claude ? "The dollar figure is Claude Code's own estimate. With a Claude plan it counts towards your plan's limits and is not a separate bill."
    : `This search uses ${ai.name}. If that service charges per token, it costs money, so check its prices first.`),
  h("div", { class: "row" }, h("button", { class: "go big", type: "submit", onclick: act(async () => {
    await save();
    await api("/runs", "POST", { mode: form.elements.mode.value });
    await nav.reload();
    window.scrollTo(0, 0);
  }) }, "Start the search")));
  return part("How far to look", "Start with Quick. You can stop at any time and keep what was found.", form);
}

// ---------- a search at work ----------

const STAGES = { plan: "Plan where to look", discover: "Search the web", sites: "Find the official pages", read: "Read them and check the rules", programmes: "Match programmes to your CV" };

function progress(run) {
  const log = h("ol", { class: "log", reversed: true, tabindex: 0, "aria-label": "Everything it has done" }), now = h("p", { role: "status", "aria-live": "polite" }, "Starting…");
  const stages = Object.fromEntries(Object.entries(STAGES).map(([id, name]) => [id, h("li", {}, name)]));
  const tally = h("p", { class: "tally" }, "Nothing found yet."), judged = h("div", { class: "judged" });
  const box = h("section", {}, head("Searching", run.mode === "quick" ? "A quick search usually takes about 10 minutes. You can leave this page open and do something else."
    : "A deep search can take more than an hour. You can leave this page open and do something else.", h("a", { class: "button", href: `#/results/${run.id}` }, "See results so far"), h("button", { onclick: act(async (b) => {
    b.textContent = "Stopping…";
    try { await api(`/runs/${run.id}/stop`, "POST"); } catch (error) { b.textContent = "Stop and keep results"; throw error; }
    location.hash = `#/results/${run.id}`;
  }) }, "Stop and keep results")),
  h("div", { class: "working" }, h("div", {}, h("ol", { class: "stages" }, Object.values(stages)), tally, judged), h("div", {}, h("h2", {}, "Search log"), log)));
  const look = async () => { // which stage it is at, and how far it got
    const state = await api(`/runs/${run.id}`).catch(() => null);
    if (!state) return;
    const names = Object.keys(STAGES), at = names.indexOf(state.run.stage), counts = Object.entries(state.coverage.verdicts).filter(([, n]) => n);
    names.forEach((name, i) => { stages[name].className = i < at ? "past" : i === at ? "now" : ""; });
    if (at >= 0 && now.parentNode !== stages[names[at]]) stages[names[at]].append(now);
    if (state.coverage.leads) tally.textContent = `${plural(state.coverage.leads, "programme")} found, ${plural(state.coverage.pages_read, "page")} read.`;
    judged.replaceChildren(...counts.map(([v, n]) => h("span", {}, verdict(v), ` ${n}`)));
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
