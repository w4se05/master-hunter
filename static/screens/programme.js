import { act, api, day, deadline, facts, fitness, funding, h, head, link, lower, moment, money, nav, notice, NO_LIST, pairs, part, plural, question, quote, say, shut, toast, trackButton, verdict } from "../ui.js";

// Which part of the record a rule belongs to. A rule the engine adds later lands under "About you" instead of disappearing.
const ACADEMIC = ["level", "field", "degree", "grade", "english", "language", "other_language", "work"], FUNDS = ["tuition", "living", "duration", "round"];
const FIRST = { fail: 0, unknown: 1, pass: 2 }, WORD = { pass: "Pass", unknown: "Open", fail: "Fails" };

export async function programmeScreen(id) {
  const [lead, { profile }] = await Promise.all([api(`/leads/${id}`), api("/state")]), r = lead.result;
  const again = h("button", { onclick: act(async (b) => {
    b.textContent = "Reading again, up to 5 minutes…";
    try { await api(`/leads/${id}/recheck`, "POST"); await nav.reload(); toast("Checked again just now."); } finally { b.textContent = "Read it again"; }
  }) }, "Read it again");
  const official = lead.url && link(lead.url, "Official page");
  if (official) official.className = "button";
  const top = [h("a", { class: "back", href: `#/results/${lead.run_id}` }, "Results"), head(lead.name, [lead.funder, lead.country].filter(Boolean).join(" · "), r && [trackButton(lead, r.verdict === "No" ? "" : "go"), official, again])];
  if (!r) return [...top, lead.error ? notice("bad", h("p", {}, h("b", {}, "This page could not be read. "), lead.error))
    : notice("", h("p", {}, h("b", {}, "Not read yet. "), "The search found this but had no room left to read it.")),
  h("div", { class: "row" }, lead.url && again, official, trackButton(lead))];

  const open = r.rules.filter((x) => x.status !== "pass"), listed = open.filter((x) => !x.note.startsWith(NO_LIST)), silent = open.filter((x) => x.note.startsWith(NO_LIST));
  const rows = new Map(r.rules.map((x) => [x, ruleRow(x)]));
  const rules = (list) => h("ul", { class: "rules" }, [...list].sort((a, b) => FIRST[a.status] - FIRST[b.status]).map((x) => rows.get(x)));
  const go = (rule) => { const row = rows.get(rule); row.querySelector("details")?.setAttribute("open", ""); row.scrollIntoView({ block: "center" }); row.focus({ preventScroll: true }); };
  const mine = open.some((x) => /your profile/.test(x.note)) && h("p", { class: "small" }, "Some of this is up to you: ", h("a", { href: "#/profile" }, "complete your profile"), ", then read it again.");
  const care = [...r.warnings, ...(r.old_intake ? ["The pages describe an older intake. Rules and money may have changed."] : [])];
  const strip = h("dl", { class: "strip" }, [["Eligibility", [verdict(r.verdict), h("span", { class: "sub" }, r.verdict === "Check" ? `${plural(open.length, "question")} open, ${r.rules.length - open.length} rules pass` : say(r.why))]],
    ["Academic fit", r.fit ? [fitness(r.programmes?.[0]?.level ?? r.fit.level), h("span", { class: "sub" }, "The AI's opinion of the content. It never changes eligibility.")] : h("span", { class: "none" }, "Not judged")],
    ["Deadline", deadline(r.round)], ["Funding", money(r.money)]].map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v))));

  const body = [part("Next step", null, h("p", { class: "next" }, say(r.next)), mine, care.length > 0 && h("ul", { class: "care" }, care.map((w) => h("li", {}, say(w)))))];
  if (open.length || r.conflicts.length) body.push(part(r.verdict !== "No" ? "Unresolved questions" : listed.every((x) => x.status === "fail") ? "What rules you out" : "What rules you out, and what is open",
    r.verdict === "No" ? "Each one opens the exact words." : "Settle these before you spend time on an application.",
    h("ol", { class: `questions${r.verdict === "No" ? " failed" : ""}` }, listed.map((x) => h("li", {}, h("button", { class: "text", onclick: () => go(x) }, x.status === "fail" ? `${x.label}: fails` : question(x.label)), h("p", {}, say(x.note)))),
      silent.length > 0 && h("li", {}, h("b", {}, "The full list of requirements"), h("p", {}, `We did not find it. There may be a rule about ${silent.map((x) => x.note.slice(NO_LIST.length, -1)).join(", ")}.`))),
    r.conflicts.map((c) => h("div", { class: "conflict" }, h("h3", {}, `The pages are not clear about this: ${lower(c.label)}`), [...new Map(c.evidence.map((e) => [e.quote + e.url, e])).values()].map(quote))))); // two values can come from one sentence
  if (r.fit) body.push(part("Academic fit", "What you bring, next to what the programme teaches.", h("p", { class: "statement" }, fitness(r.fit.level), r.fit.why), r.fit.points.length > 0 && pairs(r.fit.points),
    r.fit.gap && h("p", {}, h("b", {}, "What may be missing: "), r.fit.gap)));
  if (r.programmes) body.push(part("Programmes you could choose", "Fullride read these programme pages. It did not check that this scholarship can be used for them, so ask the university first.", r.programmes.length
    ? r.programmes.map((p) => h("article", { class: "choice-full" }, h("h3", {}, link(p.url, p.name)), h("p", { class: "soft" }, p.university), h("p", {}, fitness(p.level), p.why), p.gap && h("p", {}, h("b", {}, "What may be missing: "), p.gap),
      !p.english && h("p", { class: "guess" }, "The pages we read do not say that it is taught in English."), shut("Where it meets your CV", pairs(p.points), p.english && quote(p.english))))
    : h("p", {}, "No programme that clearly fits you was found this time. Read it again to look once more.")));

  const academic = r.rules.filter((x) => ACADEMIC.includes(x.id)), funds = r.rules.filter((x) => FUNDS.includes(x.id)), personal = r.rules.filter((x) => !academic.includes(x) && !funds.includes(x));
  const f = funding(r.money), passes = (list) => `${list.filter((x) => x.status === "pass").length} of ${list.length} pass.`;
  if (academic.length) body.push(part("Academic requirements", passes(academic), rules(academic)));
  if (personal.length) body.push(part("Requirements about you", passes(personal), rules(personal)));
  body.push(part("Funding and tuition", funds.length ? passes(funds) : null, facts([["Tuition", f.tuition ?? h("span", { class: "guess" }, "Not confirmed")], ["Living costs", f.living ?? h("span", { class: "guess" }, "Not confirmed")]]), funds.length > 0 && rules(funds)));
  if (r.round) body.push(part("Timeline", r.round.projected ? h("span", { class: "guess" }, "Projected. These dates repeat the last known round and are not confirmed.") : `Dates published for the ${r.round.intake ?? "next"} intake.`, timeline(r.round, profile)));
  body.push(part("Documents", null, r.documents.length ? h("ul", { class: "documents" }, r.documents.map((d) => h("li", {}, d.value, d.label && h("span", { class: "soft" }, ` ${d.label}`)))) : h("p", { class: "soft" }, "The pages we read do not list documents.")),
    part("Sources", `Last read ${moment(r.checked)}.`, h("ul", { class: "plain sources" }, lead.pages.map((p) => h("li", {}, link(p.url), h("span", { class: p.error ? "guess" : "soft" }, p.error ? ` Could not be read: ${p.error}` : ` Read ${moment(p.fetched)}`)))),
      r.rejected.length > 0 && shut(`Claims thrown away (${r.rejected.length})`, h("p", {}, "The AI also claimed these. They were dropped because the page does not prove them."),
        h("ul", { class: "plain" }, r.rejected.map((c) => h("li", {}, `${c.field.replaceAll("_", " ")}: ${c.value}. ${c.why}`))))));
  return [...top, strip, h("div", { class: "record" }, body)];
}

function ruleRow(x) { // one line; it opens to the exact words it rests on
  const line = [h("span", { class: `state s-${x.status}` }, WORD[x.status]), h("b", {}, x.label), h("span", {}, say(x.note))];
  return h("li", { tabindex: -1 }, x.evidence.length ? h("details", {}, h("summary", {}, line, h("span", { class: "proof" }, plural(x.evidence.length, "quote"))), x.evidence.map(quote)) : h("div", { class: "bare" }, line));
}

function timeline(round, profile) { // the programme's dates with the user's own two days between them
  const mine = [{ name: "Today", date: new Date().toLocaleDateString("en-CA"), own: true }, profile?.graduation_date && { name: "You graduate", date: profile.graduation_date, own: true }];
  const steps = [round.opens && { name: "Applications open", date: round.opens }, ...round.steps, { name: "Applications close", date: round.closes, key: true }, round.start && { name: "Studies start", date: round.start }, ...mine];
  return h("ol", { class: `timeline ${round.projected ? "projected" : ""}` }, steps.filter(Boolean).sort((a, b) => a.date.localeCompare(b.date))
    .map((s) => h("li", { class: s.own ? "own" : s.key ? "key" : "" }, h("time", { datetime: s.date }, day(s.date)), h("span", {}, s.name))));
}
