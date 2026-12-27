// What every screen shares: building the page, moving between screens, and keeping the class on the phone.
import { all, get, newId, put, remove } from "./db.js";
import { icon } from "./draw.js";
import { quiet, say, stopListening, voiceUrl } from "./sound.js";
import { LANGUAGES, language, setLanguage, spoken, t } from "./text.js";

export const state = { school: null, waiting: [], offline: false, limited: false };
export const nameOf = (skill) => state.school.skills[skill]?.[language] ?? "";
export const childOf = (id) => state.school.students.find((s) => s.id === Number(id));

// ---- Building the page ----

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key in node && !key.startsWith("aria")) node[key] = value; else node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false && child !== ""));
  return node;
}

// Only for our own drawings, never for text from a person or an AI.
export function art(drawing) {
  const holder = document.createElement("template");
  holder.innerHTML = drawing;
  return holder.content;
}

export function button(className, label, onclick, picture) {
  return el("button", { type: "button", className, onclick }, picture ? art(icon(picture)) : null, label);
}

export const iconButton = (picture, label, onclick) =>
  el("button", { type: "button", onclick, "aria-label": label, title: label }, art(icon(picture)));

let hiding;
export function notice(text) {
  const box = document.getElementById("notice");
  box.textContent = text;
  box.hidden = false;
  clearTimeout(hiding);
  hiding = setTimeout(() => { box.hidden = true; }, 5000);
}

// ---- Screens ----

const screens = {};
export const addScreens = (more) => Object.assign(screens, more);
export const go = (place) => { if (location.hash === `#${place}`) render(); else location.hash = place; };

let leave = null; // tidies up the screen that is open, such as its camera
let update = null; // shows new class data on the screen that is open

export function render() {
  leave?.();
  stopListening?.(false);
  quiet();
  const [name, ...rest] = decodeURIComponent(location.hash.slice(1)).split("/");
  const screen = !state.school ? "sign_in" : screens[name] && name !== "sign_in" ? name : "who";
  const page = screens[screen](...rest);
  leave = page.leave;
  update = page.update === undefined ? render : page.update;
  document.getElementById("app").replaceChildren(...page.parts);
  shown(screen);
}

let shown = () => {};
export const whenShown = (tell) => { shown = tell; };

function redraw() {
  if (!update || document.activeElement?.matches("input:not([type=file]), textarea, select")) return;
  if (update !== render) {
    update();
    return shown();
  }
  const place = document.querySelector("main")?.scrollTop ?? 0;
  render();
  document.querySelector("main")?.scrollTo(0, place);
}

export function header(title, { back, lines, look = "" } = {}) {
  const choice = el("select", { "aria-label": "Language", onchange: () => { setLanguage(choice.value); render(); sync(); } },
    Object.entries(LANGUAGES).map(([code, name]) => el("option", { value: code, selected: code === language }, name)));
  return el("header", { className: look },
    back ? iconButton("back", t("back"), () => go(back)) : null, el("h1", {}, title), choice,
    lines ? iconButton("say", t("listen"), () => read(...lines())) : null);
}

const aloud = (lines) => say(...lines.filter(Boolean).map(spoken));
export const readIfPossible = (...lines) => aloud(lines); // for what is read without being asked
export async function read(...lines) {
  if (await aloud(lines) === false) notice(t("no_voice"));
}

// ---- Talking to the server ----

export async function api(path, { json, ...options } = {}) {
  if (json) Object.assign(options, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(json) });
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) throw Object.assign(new Error(path), { status: response.status });
  return response.json();
}

// Runs work while the button waits, and tells the person if it failed.
export async function during(control, work, explain = () => t("no_net")) {
  control.disabled = true;
  try {
    return await work();
  } catch (error) {
    console.error(error);
    notice(explain(error));
  } finally {
    control.disabled = false;
  }
}

export async function keepClass(school) {
  const before = JSON.stringify(state.school);
  state.school = school;
  await put("kept", "class", school);
  return JSON.stringify(school) !== before;
}

export async function openSaved() {
  try {
    state.school = await get("kept", "class") ?? null;
    state.waiting = await myScans();
  } catch (error) {
    console.error(error); // storage is off, so the app still works with internet
  }
}

const myScans = async () => (await all("scans")).filter((scan) => scan.teacher === state.school?.teacher.id);

export async function saveScan(blob, sample = 0) {
  const scan = { id: newId(), teacher: state.school.teacher.id, blob, sample, taken: Date.now() };
  await put("scans", scan.id, scan);
  state.waiting = await myScans();
  sync();
  return scan.id;
}

export async function saveResult(result) {
  await put("results", result.id, { ...result, teacher: state.school.teacher.id });
  await put("kept", "class", state.school);
  sync();
}

// ---- Keeping the phone and the server the same ----

async function send() {
  const mine = state.school.teacher.id;
  for (const { teacher, ...result } of await all("results")) {
    if (teacher !== mine) continue;
    try {
      await api("/results", { json: result });
    } catch (error) {
      if (![404, 422].includes(error.status)) throw error; // the child or skill is gone, so it can never be sent
    }
    await remove("results", result.id);
  }
  state.limited = false;
  for (const scan of (await myScans()).sort((a, b) => a.taken - b.taken)) {
    try {
      await api(`/scans?language=${language}`, { method: "POST", headers: { "X-Upload-Id": scan.id, "X-Sample": scan.sample ?? 0 }, body: scan.blob });
    } catch (error) {
      if (error.status === 429) { state.limited = true; break; }
      if (![409, 413, 415].includes(error.status)) throw error;
      if (error.status !== 409) notice(t("photo_failed"));
    }
    await remove("scans", scan.id);
    state.waiting = await myScans();
  }
}

let running = null, again = false, timer;
let pause = 0; // how long to wait before asking again whether pages have been read

// Asks only about the pages while they are being read, because the whole class is slow to work out.
async function stillReading() {
  const reading = (scans) => scans.filter((scan) => scan.status === "reading").length;
  const before = reading(state.school.scans);
  if (!before || state.waiting.length || (await all("results")).length) return false;
  const scans = await api("/scans");
  const left = reading(scans);
  if (!left) return false; // done, so the whole class is needed
  pause = left < before ? 3000 : Math.min(pause * 1.4, 30000);
  state.school.scans = scans;
  return true;
}

// asked is false when only the clock wants to know, and not the person.
export function sync(asked = true) {
  again = asked || again === "asked" ? "asked" : "clock";
  running ??= (async () => {
    let changed = false;
    while (again) {
      const why = again;
      again = false;
      changed = await syncOnce(why === "asked") || changed;
    }
    running = null;
    if (changed) redraw();
    fetchLessons();
  })();
  return running;
}

async function syncOnce(asked) {
  clearTimeout(timer);
  const before = [state.offline, state.limited, state.waiting.length].join();
  let changed = false, wait = 60000;
  try {
    if (state.school && !asked && await stillReading()) {
      changed = true;
      wait = pause;
    } else {
      if (state.school) await send();
      changed = await keepClass(await api("/class"));
      if (state.school.scans.some((scan) => scan.status === "reading")) wait = pause = 3000;
    }
    state.offline = false;
  } catch (error) {
    if (error.status === 401) {
      changed = Boolean(state.school);
      await forget();
      return changed;
    }
    console.error(error);
    state.offline = true;
    if (state.waiting.length) wait = 20000;
  }
  if (state.school) timer = setTimeout(() => sync(false), wait);
  return changed || before !== [state.offline, state.limited, state.waiting.length].join();
}

export async function forget() {
  state.school = null;
  await remove("kept", "class");
}

// ---- Lessons and activities, saved so they open without internet ----

export async function saved(path) {
  const found = await get("kept", path).catch(() => null);
  if (found) return found;
  const fresh = await api(path);
  await put("kept", path, fresh).catch(console.error);
  return fresh;
}
// The lesson on the phone now, and a newer one for next time, because lessons gain questions as they are used.
export async function savedLesson(skill) {
  const path = lessonPath(skill);
  const lesson = await saved(path);
  if (!state.offline) api(path).then((fresh) => put("kept", path, fresh)).catch(() => {});
  return lesson;
}
// A lesson that is already on the phone, or null. For what a child can do without.
export const lessonIfKept = (skill) => get("kept", lessonPath(skill)).catch(() => null);
export const lessonPath = (skill) => `/lesson?${new URLSearchParams({ skill, language })}`;
export const activityPath = ({ skill, slip }) => `/activity?${new URLSearchParams({ skill, language, slip })}`;
const lessonLines = (lesson) => [...lesson.explain.map((slide) => slide.say), ...lesson.questions.flatMap((q) => [q.q, q.hint])].filter(Boolean);

// A lower skill to go back to when a lesson is too hard: the nearest one that is not known yet, or simply the one before.
export function easier(student, skill) {
  const needs = state.school.skills[skill].needs.filter((need) => state.school.skills[need]);
  return needs.find((need) => student.states[need] !== "known") ?? needs.at(-1);
}

// A child nobody knows anything about yet.
export const isNew = (student) => !student.checked && !Object.keys(student.states).length && state.school.starting;

let fetching = false;
async function fetchLessons() {
  if (fetching || state.offline || !state.school) return;
  fetching = true;
  const chosen = language; // the person may change it while this runs
  try {
    const next = [...new Set(state.school.students.map((s) => s.next?.skill).filter(Boolean))];
    const others = state.school.students.flatMap((s) => (s.next ? [s.then, easier(s, s.next.skill)] : []));
    for (const group of state.school.groups) await saved(activityPath(group));
    const lessons = [];
    for (const skill of new Set([...next, ...others.filter(Boolean), ...state.school.students.map((s) => s.review).filter(Boolean)])) lessons.push(await saved(lessonPath(skill)));
    // A new child's first check may ask about any skill, so all of them must be on the phone.
    if (!state.school.teacher.demo) {
      const top = Math.max(0, ...state.school.students.filter(isNew).map((s) => s.class_level));
      for (const skill of state.school.starting) if (state.school.skills[skill].level <= top) await saved(lessonPath(skill));
    }
    // Voices are large, so they are fetched early only on a good connection that is not saving data.
    const line = navigator.connection;
    if (line?.saveData || (line && line.effectiveType !== "4g")) return;
    const nearest = lessons.slice(0, Math.min(next.length, state.school.teacher.demo ? 1 : 3));
    for (const text of [t("good"), t("try_again"), ...nearest.flatMap(lessonLines)]) {
      if (chosen !== language) break;
      await fetch(voiceUrl(spoken(text)));
    }
  } catch (error) {
    console.error(error); // they are fetched again after the next sync
  } finally {
    fetching = false;
    if (chosen !== language) fetchLessons();
  }
}
