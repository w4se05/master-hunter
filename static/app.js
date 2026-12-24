// The shell: which screen is open, who is reading, and the reading light.
import { api, day, h, head, nav, notice } from "./ui.js";
import { compareScreen, resultsScreen } from "./screens/results.js";
import { programmeScreen } from "./screens/programme.js";
import { profileScreen } from "./screens/profile.js";
import { quiet, searchScreen } from "./screens/search.js";
import { trackedScreen } from "./screens/tracked.js";

const main = document.getElementById("main");
const SCREENS = { "": searchScreen, results: resultsScreen, compare: compareScreen, lead: programmeScreen, tracked: trackedScreen, profile: profileScreen };
let visit = 0;

async function route() {
  const mine = ++visit;
  quiet();
  const [, name = "", id] = location.hash.split("/");
  for (const a of document.querySelectorAll(".masthead nav a")) {
    const here = a.getAttribute("href") === `#/${["lead", "compare"].includes(name) ? "results" : name}`;
    here ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  }
  main.setAttribute("aria-busy", "true");
  let parts;
  try { parts = await (SCREENS[name] ?? searchScreen)(id); } catch (error) {
    parts = [head("That did not work"), notice("bad", h("p", {}, error.message)), h("button", { onclick: () => route() }, "Try again")];
  }
  if (mine !== visit) return; // the user already went somewhere else
  main.removeAttribute("aria-busy");
  main.replaceChildren(...parts.flat(Infinity).filter(Boolean));
  document.title = `${main.querySelector("h1")?.textContent ?? "Search"} · Fullride`;
  const { profile: p } = await api("/state").catch(() => ({})); // what every programme is held against
  document.getElementById("you").replaceChildren(...(p ? [h("a", { href: "#/profile" }, p.degree || p.fields.join(", ")), ` graduating ${day(p.graduation_date)}`] : []));
}
nav.reload = route;

const theme = document.getElementById("theme"), root = document.documentElement;
const label = () => { theme.textContent = root.dataset.theme === "night" ? "Paper" : "Night"; theme.setAttribute("aria-label", `Switch to the ${theme.textContent.toLowerCase()} theme`); };
theme.addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "night" ? "paper" : "night";
  try { localStorage.setItem("theme", root.dataset.theme); } catch { /* private window: the choice lasts until the page closes */ }
  label();
});
label();

window.addEventListener("hashchange", async () => {
  if (!location.hash.startsWith("#/")) return; // the skip link
  await route();
  window.scrollTo(0, 0);
  main.focus({ preventScroll: true });
});
route();
