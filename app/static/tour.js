// Five steps that show a visitor what the app does, using the made-up class.
import { art, button, childOf, el, go, state } from "./core.js";
import { icon } from "./draw.js";
import { t } from "./text.js";

const seenKey = () => `tour-${state.school.teacher.id}`;
const seen = () => { try { return localStorage.getItem(seenKey()) ?? ""; } catch { return ""; } };
export const visiting = () => Boolean(state.school?.teacher.demo);

// Remembers that a visitor opened a screen that is one of the steps.
export function visit(screen) {
  if (!visiting() || !["found", "lesson"].includes(screen) || seen().includes(screen)) return;
  try { localStorage.setItem(seenKey(), `${seen()} ${screen}`); } catch { /* the step just stays open */ }
}

export function steps() {
  const { scans, asks, goals, groups, students } = state.school;
  const read = scans.length > 0 && scans.every((scan) => scan.status !== "reading");
  const child = childOf(groups[0]?.students[0]) ?? students[0];
  return [["scan", "scan", scans.length > 0], ["help", "doubts", read && !asks.length], ["found", "found", seen().includes("found")],
    ["map", "teach", goals.length > 0], ["lesson", `lesson/${child?.id}`, seen().includes("lesson")]]
    .map(([name, place, done]) => ({ label: t(`tour_${name}`), place, done }));
}

export function nextStep() {
  if (!visiting()) return null;
  const all = steps();
  const n = all.findIndex((step) => !step.done);
  if (n < 0) return el("p", { className: "card sunny next" }, t("tour_done"));
  return el("button", { type: "button", className: "card sunny next", onclick: () => go(all[n].place) }, el("span", { className: "soft" }, t("tour_n", { n: n + 1 })),
    el("div", { className: "row" }, el("h3", { className: "grow" }, all[n].label), art(icon("play"))));
}

// Fills the empty space beside the app on a computer.
export function about() {
  const list = visiting() ? [el("h2", {}, t("tour")), el("ol", {}, steps().map((step, n) =>
    el("li", {}, button(step.done ? "done" : "", step.label, () => go(step.place)), el("span", { className: "dot" }, step.done ? "✓" : String(n + 1)))))]
    : [el("ol", {}, [1, 2, 3].map((n) => el("li", {}, el("p", {}, t(`pitch_${n}`)), el("span", { className: "dot" }, String(n)))))];
  document.getElementById("about").replaceChildren(el("h1", {}, "chatr"), el("p", { className: "lead" }, t("pitch")), ...list,
    el("p", { className: "address" }, t("on_phone"), " ", el("b", {}, location.host)));
}
