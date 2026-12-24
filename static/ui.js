// Shared parts. Page text and model text only ever enter the page through text nodes, so it cannot become markup.
const token = document.querySelector("meta[name=session-token]").content;

export function h(tag, props = {}, ...children) {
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

function svg(tag, props, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(props)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

export function link(url, text) { // only http and https addresses become links
  return /^https?:\/\//i.test(url ?? "") ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text ?? url)
    : h("span", {}, text ?? url ?? "");
}

export let ai = { name: "Claude", claude: true, problem: null }; // who receives the text; every /state answer says so

export async function api(path, method = "GET", body) {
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

// Set by app.js, so a screen can redraw itself without importing the router.
export const nav = { reload: () => {} };

// ---------- messages ----------

let toastTimer;
export function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.textContent = ""; }, 6000);
}

// A button that cannot be pressed twice and reports errors beside itself. Work that returns true leaves it switched off.
export const act = (work) => async (event) => {
  const button = event.currentTarget, place = button.parentElement;
  event.preventDefault();
  button.disabled = true;
  place.querySelector(":scope > .problem")?.remove();
  let done = false;
  try { done = await work(button); } catch (error) { place.append(h("p", { class: "problem", role: "alert" }, error.message)); } finally { button.disabled = done === true; }
};

export function ask(question, detail, yes) { // resolves to true only if the user presses `yes`
  return new Promise((resolve) => {
    const box = h("dialog", { "aria-labelledby": "ask", onclose: () => { box.remove(); resolve(box.returnValue === "yes"); } },
      h("h2", { id: "ask" }, question), h("p", {}, detail),
      h("div", { class: "row" }, h("button", { onclick: () => box.close("yes") }, yes), h("button", { class: "text", autofocus: true, onclick: () => box.close("") }, "Cancel")));
    document.body.append(box);
    box.showModal();
  });
}

export const notice = (kind, ...children) => h("div", { class: `notice ${kind}` }, ...children);
// The symbol, repeated: side by side it becomes an arcade.
const VAULT = "M0 0H54V13H42A24 24 0 0 0 18 37H54V50H42A24 24 0 0 0 18 74H0Z";
export const arcade = (n) => svg("svg", { viewBox: `0 0 ${n * 46 + 8} 74`, class: "arcade", "aria-hidden": "true" },
  ...Array.from({ length: n }, (_, i) => svg("path", { d: VAULT, transform: `translate(${i * 46} 0)` })));
export const empty = (title, text, href, label) => h("div", { class: "empty" }, arcade(5), h("h1", {}, title), h("p", { class: "lead" }, text), h("a", { class: "button go", href }, label));

// ---------- words and dates ----------

export const day = (iso) => iso ? new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB",
  { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "";
export const clock = (iso) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
export const moment = (iso) => iso ? new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "";
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const left = (days) => days < 0 ? `closed ${plural(-days, "day")} ago` : days === 0 ? "closes today" : `${plural(days, "day")} left`;
export const wait = (days) => days < 0 ? left(days) : days === 0 ? "today" : days > 400 ? `${Math.round(days / 30.44)} months` : plural(days, "day"); // short, for columns
export const lower = (text) => text[0].toLowerCase() + text.slice(1);
// The engine writes 2029-11-03, and 08-05 for a day without a year. People read 3 Nov 2029 and 5 Aug.
export const say = (text) => (text ?? "").replace(/\b\d{4}-\d{2}-\d{2}\b/g, day)
  .replace(/(opened around )(\d{2}-\d{2})\b/g, (_, before, md) => before + day(`2000-${md}`).replace(" 2000", ""));

// ---------- the two judgements ----------
// Eligibility is worked out from rules: a doorway, in colour. Academic fit is an opinion: a plain ink measure. They never share a form.

const DOOR = "M1.500 15V7A5.500 5.500 0 0 1 12.500 7V15Z";
const DOORS = { Match: [[DOOR, "on"]], Check: [["M1.500 15V7A5.500 5.500 0 0 1 7 1.500V15Z", "on"], [DOOR, ""]], Later: [[DOOR, "dash"]], No: [[DOOR, ""], ["M1.500 15 12 4", ""]] };
export const verdict = (v) => h("span", { class: `verdict v-${v}` },
  svg("svg", { viewBox: "0 0 14 16", "aria-hidden": "true" }, ...DOORS[v].map(([d, look]) => svg("path", { d, class: look }))), v);

export const FIT_WORD = { strong: "Strong fit", good: "Good fit", open: "You pick the programme", unclear: "Fit unclear", weak: "Weak fit" };
const FIT_STEPS = { strong: 3, good: 2, weak: 1 };
export const fitness = (level) => h("span", { class: "fit" }, FIT_STEPS[level] && svg("svg", { viewBox: "0 0 34 8", "aria-hidden": "true" },
  ...[0, 1, 2].map((i) => svg("rect", { x: i * 12 + .5, y: .5, width: 9, height: 7, class: i < FIT_STEPS[level] ? "on" : "" }))), FIT_WORD[level] ?? "Not judged");

export const MEANING = { Match: "You pass every rule, and official pages say so for your own start year.", Check: "Nothing rules you out, but something is still unknown.",
  Later: "You qualify, but only in a later round than your first possible one.", No: "A rule fails. The reason and the exact words are shown." };

// ---------- facts about a programme ----------

export const deadline = (r) => r ? [h("span", { class: `date ${r.projected ? "projected" : ""}` }, day(r.deadline)),
  h("span", { class: "sub" }, r.projected ? h("span", { class: "guess" }, "Projected") : "Published", ` · ${wait(r.days_left)}`)]
  : [h("span", { class: "none" }, "No date found")];

export function funding(money) { // the engine joins tuition and living costs in one sentence; here they are told apart
  const parts = (money ?? "").split(", "), tuition = parts.find((p) => /tuition/i.test(p)), living = parts.filter((p) => p !== tuition).join(", ");
  if (money === "Money not confirmed") return { tuition: null, living: null };
  return { tuition: { "No tuition": "Tuition not paid", "Part of tuition": "Only part of tuition paid" }[tuition] ?? tuition ?? null, living: living ? living[0].toUpperCase() + living.slice(1) : null };
}
export const money = (text) => { const f = funding(text);
  return [f.living ? h("span", { class: "amount" }, f.living) : h("span", { class: "none" }, "Living costs not confirmed"),
    h("span", { class: "sub" }, f.tuition ?? h("span", { class: "guess" }, "Tuition not confirmed"))]; };

// A rule is named after what passing looks like ("Tuition paid"). While it is open, that reads like a yes, so it is asked as a question.
const OPEN = { "master's level": "Whether it funds a master's", "tuition paid": "Whether tuition is paid", "living costs paid": "Whether it pays enough to live on",
  "paid for the whole degree": "Whether it lasts the whole degree", "taught in english": "Whether it is taught in English", "no other language needed": "Whether another language is needed",
  "your nationality": "Whether your nationality may apply", "your field of study": "Whether your field may apply", "degree finished in time": "When your degree must be finished",
  "work experience": "Whether work experience is needed", age: "Whether there is an age limit for you", "time lived in a country": "Whether a residence limit applies",
  "grade or rank": "Whether your grade is enough", "english score": "Whether your English score is enough", "this round is announced and funded": "Whether this round is confirmed",
  "second check": "A statement that speaks against this" };
export const question = (label) => OPEN[label.toLowerCase()] ?? label[0].toUpperCase() + label.slice(1);
export const openOf = (why) => why?.match(/^Still unknown: (.*)\.$/)?.[1].split(", ").map(question) ?? [];
export const NO_LIST = "We did not find the official list of requirements, so there may be a rule about ";

// ---------- where a statement comes from ----------
// Set in the serif: words from the world, a page or your CV. Set in the sans: what Fullride makes of them.

const source = (e) => h("cite", {}, e.official ? "Official page" : h("span", { class: "guess" }, "Not confirmed as official"),
  e.intake && `, about the ${e.intake} intake${e.old ? " (an older one)" : ""}`, ": ", link(e.url, e.url.replace(/^https?:\/\/(www\.)?/, "")));
export const quote = (e) => h("blockquote", { class: e.official ? "" : "unproven" }, h("p", {}, `“${e.quote}”`), source(e));
export const pairs = (points) => h("div", { class: "pairs" }, h("div", { class: "pairs-head", "aria-hidden": "true" }, h("span", {}, "From your CV"), h("span", {}, "From their page")),
  [...Map.groupBy(points, (p) => p.yours)].map(([yours, theirs]) => h("div", { class: "pair" }, h("p", { class: "yours" }, h("span", { class: "hidden" }, "Your CV: "), yours), h("div", {}, theirs.map(quote)))));

// ---------- layout ----------

export const head = (title, text, ...actions) => h("header", { class: "head" }, h("div", {}, h("h1", { tabindex: -1 }, title), text && h("p", { class: "soft" }, text)), h("div", { class: "row" }, actions));
export const facts = (rows, look = "") => h("dl", { class: `facts ${look}` }, rows.filter(([, v]) => v != null && v !== "").map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v))));
export const shut = (title, ...children) => h("details", {}, h("summary", {}, title), ...children);
export const part = (title, note, ...children) => h("section", { class: "part" }, h("div", { class: "margin" }, h("h2", {}, title), note && h("p", {}, note)), h("div", { class: "body" }, children));
export const trackButton = (lead, look = "") => h("button", { class: lead.tracked ? "" : look, disabled: lead.tracked, onclick: act(async (b) => {
  await api(`/leads/${lead.id}/track`, "POST");
  lead.tracked = true;
  toast("Added to Tracked.");
  b.textContent = "Tracked";
  b.className = "";
  return true;
}) }, lead.tracked ? "Tracked" : "Track this");
