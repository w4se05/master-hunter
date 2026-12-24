// The questions Fullride can ask, and how an answer travels between the form and the saved profile.
import { act, ai, api, h, notice } from "./ui.js";

export const field = (label, input, hint, needed) => h("label", { class: "field" }, h("span", {}, label, needed && h("i", {}, "needed")), hint && h("small", {}, hint), input);

const number = { type: "number", step: "any", min: 0, inputmode: "decimal" };
// name: label, what it settles, extra attributes of the input
const QUESTIONS = {
  graduation_date: ["Expected graduation date", "Decides which round is your first.", { type: "date", required: true }],
  fields: ["Fields of interest", "What is searched for. Separate with commas.", { required: true }],
  background: ["Skills, projects, thesis and research", "", { rows: 10, maxlength: 4000 }],
  degree: ["Degree", "For example BSc Physics."],
  university: ["University", "Stays out of every search."],
  degree_country: ["Country of the degree", "Some home-country schemes depend on it."],
  grade: ["Grade", "Settles minimum-grade rules.", number],
  grade_scale: ["Best possible grade", "The top of its scale, for example 4 or 10.", number],
  class_rank_percent: ["Class rank", "In percent. Settles rules such as “top 10%”.", number],
  english_test: ["English test", "For example IELTS. Settles English rules."],
  english_score: ["English score", "Your overall score.", number],
  work_hours: ["Work hours before graduation", "A full-time year is about 1,920. Write 0 if none.", number],
  nationality: ["Nationality", "Settles who may apply. For example Kenya."],
  birth_date: ["Birth date", "Settles age limits. Never sent to the AI.", { type: "date" }],
  lived: ["Countries you lived in", "With months, for example: Chile 6, Peru 12"],
  preferred_countries: ["Preferred countries", "Empty means anywhere. Separate with commas."],
  excluded_countries: ["Excluded countries", "Always marked No. Separate with commas."],
};
const TICKS = { masters_only: "Master's level only", full_funding_only: "Tuition and living costs paid for the whole degree. A small or symbolic fee is fine", english_only: "Taught in English" };
export const NEW_PROFILE = { masters_only: true, full_funding_only: true, english_only: true };
export const SETTLES = ["graduation_date", "fields", "nationality", "grade", "grade_scale", "class_rank_percent", "english_test", "english_score", "work_hours", "birth_date", "lived"];
export const labelOf = (name) => QUESTIONS[name]?.[0] ?? name;
export const answered = (p, name) => p[name] === 0 || (Array.isArray(p[name]) ? p[name].length > 0 : Boolean(p[name]));

const LISTS = ["fields", "preferred_countries", "excluded_countries"], NUMBERS = ["grade", "grade_scale", "class_rank_percent", "english_score", "work_hours", "birth_date"];
const shown = (p, name) => name === "lived" ? (p.lived ?? []).map((s) => `${s.country} ${s.months}`).join(", ") : LISTS.includes(name) ? (p[name] ?? []).join(", ") : p[name] ?? "";

export function input(name, p) {
  const [label, why, props = {}] = QUESTIONS[name];
  return field(label, h(name === "background" ? "textarea" : "input", { name, value: shown(p, name), autocomplete: "off", ...props }), name === "background" ? `Every programme is compared with this text. Sent to ${ai.name} during a search.` : why, props.required);
}
export const ticks = (p) => Object.entries(TICKS).map(([name, label]) => h("label", { class: "tick" }, h("input", { type: "checkbox", name, checked: p[name] }), h("span", {}, label)));

export function starters() { // the profile keeps one text; these help to cover what a match is judged on
  return h("p", { class: "starters" }, h("span", {}, "Add a line about: "), ["Bachelor thesis", "Research", "Projects", "Technical skills", "Languages", "Awards"].map((topic) =>
    h("button", { type: "button", class: "text", onclick: (e) => {
      const box = e.target.form.elements.background, start = box.value.trimEnd();
      box.value = `${start}${start ? "\n" : ""}${topic}: `;
      box.focus();
      box.setSelectionRange(box.value.length, box.value.length);
    } }, topic)));
}

function read(form, base) { // answers from this form on top of what is already saved, so a short form cannot erase the rest
  const data = { ...base }, split = (v) => v.split(",").map((s) => s.trim()).filter(Boolean);
  for (const [name, value] of new FormData(form)) {
    if (!(name in QUESTIONS)) continue;
    data[name] = LISTS.includes(name) ? split(value) : NUMBERS.includes(name) ? value || null : name !== "lived" ? value
      : split(value).map((s) => { const m = s.match(/^(.*?)\s+(\d+(?:\.\d+)?)/); return m ? { country: m[1], months: Number(m[2]) } : { country: s, months: null }; });
  }
  for (const name of Object.keys(TICKS)) if (form.elements[name]) data[name] = form.elements[name].checked;
  return data;
}

export function saver(form, base) { // returns save(), which marks the fields the server refuses
  const problem = h("div", { role: "alert" });
  form.append(problem);
  return async () => {
    form.querySelectorAll("[aria-invalid]").forEach((n) => n.removeAttribute("aria-invalid"));
    problem.replaceChildren();
    try {
      await api("/profile", "PUT", { graduation_date: "", fields: [], ...read(form, base) });
    } catch (error) {
      const names = [...new Set((error.fields ?? []).map((f) => f.loc[1]))];
      names.forEach((n) => form.elements[n]?.setAttribute("aria-invalid", "true"));
      problem.replaceChildren(notice("bad", h("p", {}, names.length ? `Check these fields: ${names.map(labelOf).join(", ")}.` : error.message)));
      const first = form.elements[names[0]];
      first?.closest("details")?.setAttribute("open", "");
      first?.focus();
      throw error;
    }
  };
}

// ---------- the CV ----------

export function cvBox(done, slim = false) { // file, then the text the AI will get, then the reading. Nothing is sent before the last step
  const text = h("textarea", { name: "cv", rows: 14, "aria-label": "CV text" }), told = h("div", { role: "status" });
  const title = h("b", {}, slim ? "Choose a newer CV" : "Choose your CV"), summary = h("summary", {}, "Paste the text instead");
  const busy = h("div", { class: "busy", hidden: true }, h("i", {}), h("p", {}, "Reading your CV. This takes about half a minute."));
  const go = h("button", { type: "button", class: "go", onclick: act(async () => {
    if (text.value.trim().length < 100) throw new Error("Choose your CV file or paste its text first.");
    busy.hidden = false;
    text.readOnly = true;
    try { done(await api("/cv/read", "POST", { text: text.value })); } finally { busy.hidden = true; text.readOnly = false; }
  }) }, "Analyse my CV");
  const sheet = h("details", { class: "sheet" }, summary, h("p", { class: "small" }, h("b", {}, `${ai.name} gets exactly this text. `), "In a file you choose, your name, email, phone, links, birth date, and addresses and referees with a label are taken out where they were found. Check the text and delete anything else you do not want to send."),
    text, h("div", { class: "row" }, go), busy);
  const load = async (file) => {
    if (!file) return;
    title.textContent = "Opening the file…";
    told.replaceChildren();
    try {
      text.value = (await api("/cv/text", "POST", file)).text;
      title.textContent = file.name;
      summary.textContent = "Check the text before it is sent";
      sheet.open = true;
      go.focus();
    } catch (error) {
      title.textContent = "Choose another file";
      told.replaceChildren(notice("bad", h("p", {}, error.message)));
    }
  };
  const file = h("input", { type: "file", accept: ".pdf,.txt", onchange: () => load(file.files[0]) });
  const over = (on) => (e) => { e.preventDefault(); drop.classList.toggle("over", on); };
  const drop = h("label", { class: `drop ${slim ? "slim" : ""}`, ondragover: over(true), ondragleave: over(false), ondrop: (e) => { over(false)(e); load(e.dataTransfer.files[0]); } },
    title, h("span", { class: "soft" }, "PDF or text file, or drop it here. It is opened on this computer and not kept."), file);
  return h("div", { class: "cv" }, drop, told, sheet);
}
