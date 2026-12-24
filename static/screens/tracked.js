import { act, api, ask, day, empty, h, head, left, nav, openOf, plural, say, toast, verdict } from "../ui.js";
import { field } from "../forms.js";

const SOON = 60; // days
const DONE = ["Applied", "Accepted", "Rejected"]; // nothing left to send

export async function trackedScreen() {
  const { items, statuses } = await api("/tracked");
  if (!items.length) return [empty("Nothing tracked yet", "Open a result and press Track this. Its deadline, your next action and your notes are kept here.", "#/results", "Go to results")];
  await Promise.all(items.map(async (i) => { i.lead = await api(`/leads/${i.lead_id}`).catch(() => null); })); // its search may be gone; the entry stays
  for (const i of items) i.days = i.date ? Math.round((Date.parse(i.date) - Date.parse(new Date().toLocaleDateString("en-CA"))) / 864e5) : null;
  const live = items.filter((i) => !DONE.includes(i.status)), soon = live.filter((i) => i.days != null && i.days <= SOON), next = live.find((i) => i.days >= 0 && i.days != null);
  const groups = [["Needs attention", `Closes within ${SOON} days, or has passed.`, soon], ["Further ahead", null, live.filter((i) => i.days > SOON)], ["No date yet", "Add a date to see these in order.", live.filter((i) => i.days == null)],
    ["Sent and decided", null, items.filter((i) => DONE.includes(i.status))]];
  return [head("Tracked", [`${plural(items.length, "programme")}. `, next ? `The next open deadline is ${day(next.date)}, ${left(next.days)}. ` : "", "Fullride never applies for you."],
    h("a", { class: "button", href: "/api/calendar.ics", download: "fullride.ics" }, "Export dates to calendar")),
  groups.filter(([, , list]) => list.length).map(([title, note, list]) => h("section", { class: "folio" }, h("header", {}, h("h2", {}, title, h("span", { class: "n" }, list.length)), note && h("p", { class: "soft small" }, note)), h("ul", {}, list.map((i) => entry(i, statuses)))))];
}

function entry(item, statuses) {
  const address = `/tracked/${encodeURIComponent(item.key)}`, r = item.lead?.result, open = openOf(r?.why);
  const form = h("form", { id: `edit-${item.lead_id}`, hidden: true, onsubmit: (e) => e.preventDefault() },
    h("div", { class: "fields" }, field("Status", h("select", { name: "status" }, statuses.map((s) => h("option", { value: s, selected: s === item.status }, s)))), field("Date", h("input", { type: "date", name: "date", value: item.date ?? "" })),
      field("Next action", h("input", { name: "next_action", maxlength: 300, value: item.next_action })), field("Notes", h("textarea", { name: "notes", rows: 3, maxlength: 5000, value: item.notes }))),
    h("div", { class: "row" }, h("button", { class: "go", onclick: act(async () => {
      const data = Object.fromEntries(new FormData(form));
      await api(address, "PUT", { ...data, date: data.date || null });
      await nav.reload();
      toast("Saved.");
    }) }, "Save"), h("button", { type: "button", class: "text", onclick: act(async () => {
      if (!await ask("Stop tracking this?", `“${item.name}” leaves your list, and your notes for it are deleted.`, "Stop tracking")) return;
      await api(address, "DELETE");
      await nav.reload();
    }) }, "Stop tracking")));
  const edit = h("button", { class: "toggle", "aria-expanded": "false", "aria-controls": form.id, "aria-label": `Edit ${item.name}`, onclick: () => {
    form.hidden = !form.hidden;
    edit.setAttribute("aria-expanded", String(!form.hidden));
    if (!form.hidden) form.elements.status.focus();
  } }, "Edit");
  return h("li", {}, h("div", { class: "when" }, item.date ? [h("span", { class: `date ${item.projected ? "projected" : ""}` }, day(item.date)), h("span", { class: "sub" }, item.projected ? h("span", { class: "guess" }, "Projected · ") : "", left(item.days))] : h("span", { class: "none" }, "No date")),
    h("div", { class: "what" }, h("h3", {}, item.lead ? h("a", { href: `#/lead/${item.lead_id}` }, item.name) : item.name), h("p", { class: "sub" }, [item.lead?.funder, item.country].filter(Boolean).join(" · ")), item.next_action && h("p", {}, h("b", {}, "Next: "), say(item.next_action)), item.notes && h("p", { class: "soft notes" }, item.notes)),
    h("div", { class: "known" }, r ? [verdict(r.verdict), h("p", { class: "sub" }, open.length ? `${open[0]}${open.length > 1 ? `, and ${plural(open.length - 1, "more question")}` : ""}` : r.verdict === "Match" ? "Nothing left open" : say(r.why))] : h("span", { class: "none" }, "Not judged")),
    h("div", { class: "stage" }, h("span", { class: "status" }, item.status), edit), form);
}
