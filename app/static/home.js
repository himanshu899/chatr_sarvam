// Learning at home: a parent starts it once, without a teacher or a code, and the child just taps their face.
import { api, art, button, during, el, forget, go, header, render, state, sync } from "./core.js";
import { face, LOOKS } from "./draw.js";
import { t } from "./text.js";

const CLASSES = [1, 2, 3, 4, 5];

// What is saved about the child, in words a parent can hear before agreeing.
export const promise = () => [t("home_saves"), t("home_never"), t("home_phone")];

function childForm(label, onDone, explain) {
  let look = Math.floor(Math.random() * 9);
  const faces = el("div", { className: "pick" });
  const draw = () => faces.replaceChildren(...Array.from({ length: Math.min(LOOKS, 9) }, (_, n) => el("button",
    { type: "button", "aria-label": `${n + 1}`, "aria-pressed": n === look, onclick: () => { look = n; draw(); } }, art(face(n)))));
  draw();
  const name = el("input", { required: true, maxLength: 20, autocomplete: "off" });
  const level = el("select", {}, CLASSES.map((n) => el("option", { value: n, selected: n === 3 }, t("class_n", { n }))));
  const submit = el("button", { className: "go" }, label);
  return el("form", { onsubmit: (event) => {
    event.preventDefault();
    if (name.value.trim()) during(submit, () => onDone({ name: name.value.trim(), class_level: Number(level.value), look }), explain);
  } }, el("label", {}, t("nickname"), name), el("label", {}, t("class"), level), el("h2", {}, t("choose_face")), faces, submit);
}

async function addChild({ name, class_level, look }) {
  const { ids } = await api("/students", { json: { names: [name.replace(/\s+/g, " ")], class_level } });
  await api(`/students/${ids[0]}`, { json: { look } });
}

export function start(enter, back) {
  const child = async (details) => {
    await enter("/home", { method: "POST" }, () => addChild(details));
  };
  return [el("div", { className: "card sunny" }, el("h2", {}, t("for_parents")), promise().map((line) => el("p", {}, line))),
    childForm(t("parent_agrees"), child, ({ status }) => t(status === 429 ? "home_full" : "no_net")), button("plain", t("back"), back)];
}

export function family() {
  const { students } = state.school;
  return { parts: [header(t("pick_face"), { look: "learn", lines: () => [t("pick_face")] }), el("main", {},
    el("div", { className: "pick" }, students.map((s) => el("button", { type: "button", onclick: () => go(`lesson/${s.id}`) }, art(face(s.look)), s.name))),
    button("plain", t("for_parents"), () => go("parents"), "children"))] };
}

function parents() {
  const erase = button("plain", t("delete_all"), () => { sure.hidden = false; sure.scrollIntoView(); });
  const yes = button("go", t("delete_yes"), () => during(yes, async () => {
    await api("/home/delete", { method: "POST" });
    await forget();
    render();
  }));
  const sure = el("div", { className: "card sunny", hidden: true }, el("p", {}, t("delete_sure")), yes);
  return { update: null, parts: [header(t("for_parents"), { back: "who", lines: promise }), el("main", {},
    state.school.students.map((s) => el("button", { type: "button", className: "card", onclick: () => go(`child/${s.id}`) },
      el("div", { className: "row" }, art(face(s.look)), el("div", { className: "grow" }, el("h3", {}, s.name), el("p", { className: "soft" }, t("see_progress")))))),
    button("plain", t("add_child"), () => go("another"), "add"),
    el("div", { className: "card" }, promise().map((line) => el("p", { className: "soft" }, line))), erase, sure)] };
}

function another() {
  return { update: null, parts: [header(t("add_child"), { back: "parents" }), el("main", {}, childForm(t("add"), async (details) => {
    await addChild(details);
    await sync();
    go("who");
  }, ({ status }) => t(status === 429 ? "home_children" : "no_net")))] };
}

export const screens = { parents, another };
