import { act, api, h, head, part, toast } from "../ui.js";
import { answered, input, labelOf, NEW_PROFILE, saver, SETTLES, starters, ticks } from "../forms.js";

export async function profileScreen() {
  const { profile } = await api("/state"), p = profile ?? NEW_PROFILE, form = h("form", { class: "record", novalidate: true, onsubmit: (e) => e.preventDefault() });
  const missing = SETTLES.filter((name) => !answered(p, name));
  // Without a profile only the two needed answers are open; every other group says what it is good for and waits.
  const group = (title, about, names, extra) => { const known = names.filter((n) => answered(p, n)).length, fields = [h("div", { class: "fields" }, names.map((n) => input(n, p))), extra];
    return part(title, `${about} ${known} of ${names.length} answered.`, profile || known ? fields : h("details", {}, h("summary", {}, `Answer ${names.length === 1 ? "this" : `these ${names.length}`}, or leave it for later`), fields)); };
  form.append(...(profile ? [] : [part("Needed", "A search cannot start without these two.", h("div", { class: "fields" }, input("graduation_date", p), input("fields", p)))]),
    group("Education", "Your degree, and how it compares.", [...(profile ? ["degree", "university", "degree_country", "graduation_date"] : ["degree", "university", "degree_country"]), "grade", "grade_scale", "class_rank_percent"]),
    group("Academic record", "What you have done and want to do. Academic fit is judged on it.", profile ? ["fields", "background"] : ["background"], starters()),
    group("Languages and work", "Many schemes set a minimum.", ["english_test", "english_score", "work_hours"]),
    group("About you", "Some scholarships depend on where you are from or how old you are.", ["nationality", "birth_date", "lived"]),
    part("What to look for", "Anything that breaks one of these is marked No.", h("div", { class: "fields" }, h("div", { class: "wide" }, ticks(p)), input("preferred_countries", p), input("excluded_countries", p))));
  const save = saver(form, p);
  form.append(h("div", { class: "row save" }, h("button", { class: "go", onclick: act(async () => {
    await save();
    toast("Profile saved.");
    location.hash = "#/";
  }) }, "Save profile")));
  return [head("Profile", profile ? (missing.length ? ["Still unanswered: ", missing.map((n) => labelOf(n).toLowerCase()).join(", "), ". Each one can settle an open question in your results."]
    : "Every question that can settle a rule is answered.") : "The quickest way is to let Fullride read your CV. You can also answer by hand.", h("a", { class: "button", href: "#/" }, profile ? "Read a newer CV" : "Read my CV")), form];
}
