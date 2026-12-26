// Opens the app: from the phone first, so it starts at once, then with the newest class from the server.
import { addScreens, api, art, button, during, el, forget, go, header, notice, openSaved, render, state, sync, whenShown } from "./core.js";
import { face, teacherFace } from "./draw.js";
import { language, LANGUAGES, setLanguage, t } from "./text.js";
import * as home from "./home.js";
import * as learner from "./learner.js";
import * as teacher from "./teacher.js";
import * as tour from "./tour.js";

const PROBLEMS = { 401: "bad_sign_in", 403: "bad_code", 409: "name_taken", 429: "too_many" };

function signIn() {
  let isNew = false, form = ""; // "" shows the three ways in, then "home" or "teacher"
  const page = el("main", {});
  const enter = async (path, options, prepare, place = "who") => {
    const slow = setTimeout(() => notice(t("starting")), 2500);
    try {
      await api(path, options);
      await prepare?.();
      await sync();
      if (!state.school) throw new Error("The class did not arrive");
    } finally {
      clearTimeout(slow);
    }
    go(place);
  };
  const draw = () => {
    const name = el("input", { autocomplete: "username", required: true, maxLength: 40 });
    const password = el("input", { type: "password", required: true, minLength: isNew ? 8 : 1, autocomplete: isNew ? "new-password" : "current-password" });
    const code = el("input", { required: isNew, autocomplete: "off" });
    const submit = el("button", { className: "go" }, t(isNew ? "sign_up" : "sign_in"));
    const account = el("form", {
      onsubmit: (event) => {
        event.preventDefault();
        const details = { name: name.value, password: password.value };
        during(submit, () => enter(isNew ? "/sign-up" : "/sign-in", { json: isNew ? { ...details, code: code.value } : details }),
          ({ status }) => t(PROBLEMS[status] ?? "no_net"));
      },
    }, el("label", {}, t("your_name"), name), el("label", {}, t(isNew ? "new_password" : "password"), password),
    isNew ? el("label", {}, t("school_code"), code) : null, submit);
    const demo = button("go", t("see_demo"), () => during(demo, () => enter("/demo", { method: "POST" }, null, "today"),
      ({ status }) => t([403, 429].includes(status) ? "demo_full" : "no_net")), "play");
    const open = (which) => () => { form = which; draw(); page.scrollTo(0, 0); };
    if (form === "home") return page.replaceChildren(...home.start(enter, open("")));
    if (form === "teacher") {
      return page.replaceChildren(el("h2", {}, t("im_teacher")), account,
        button("plain", t(isNew ? "sign_in" : "sign_up"), () => { isNew = !isNew; draw(); }), button("plain", t("back"), open("")));
    }
    const languages = el("div", { className: "languages", role: "group", "aria-label": t("choose_language") }, Object.entries(LANGUAGES).map(([code, title]) =>
      el("button", { type: "button", lang: code, "aria-pressed": code === language, onclick: () => { setLanguage(code); render(); } }, title)));
    page.replaceChildren(el("div", { className: "end" }, el("div", { className: "row" }, art(teacherFace + face(1) + face(3))), el("h2", {}, t("pitch"))),
      languages, demo, button("go calm", t("learn_home"), open("home"), "home"),
      el("p", { className: "soft", style: "text-align: center" }, t("no_teacher_needed")), button("plain", t("im_teacher"), open("teacher"), "children"));
  };
  draw();
  return { parts: [header("chatr", { lines: () => (form === "home" ? home.promise() : [t("pitch"), t("pitch_1"), t("pitch_2"), t("pitch_3")]) }), page], update: null };
}

function who() {
  if (state.school.teacher.home) return home.family();
  const choose = (place, picture, label) => el("button", { type: "button", onclick: () => go(place) }, art(picture), t(label));
  const demo = state.school.teacher.demo;
  const leave = button("plain", t("sign_out"), () => during(leave, async () => {
    await api("/sign-out", { method: "POST" });
    await forget();
    render();
  }));
  return { parts: [header(t("who"), { lines: () => [t("who"), t("teacher"), t("learner")] }), demo ? el("p", { className: "strap" }, t("demo_note")) : null,
    el("main", {}, el("div", { className: "who" }, choose("today", teacherFace, "teacher"), choose("pick", face(1), "learner")),
      el("p", { className: "soft", style: "text-align: center" }, demo ? t("one_phone") : state.school.teacher.name), leave)].filter(Boolean) };
}

addScreens({ sign_in: signIn, who, ...teacher.screens, ...home.screens, ...learner.screens });
setLanguage(language);
whenShown((screen) => {
  if (screen) tour.visit(screen);
  tour.about();
});
addEventListener("hashchange", render);
addEventListener("online", () => sync());
document.addEventListener("visibilitychange", () => { if (!document.hidden) sync(); });
if (navigator.serviceWorker) {
  // A new version is shown at once, unless the person has already started something.
  const older = navigator.serviceWorker.controller;
  let busy = false;
  for (const kind of ["pointerdown", "keydown"]) addEventListener(kind, () => { busy = true; }, { once: true, capture: true });
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (older && !busy) location.reload(); });
  navigator.serviceWorker.register("/sw.js").catch(console.error);
}
navigator.storage?.persist?.(); // asks the phone not to clear photos that are waiting to be sent

await openSaved();
render();
sync();
