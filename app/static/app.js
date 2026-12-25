// Opens the app: from the phone first, so it starts at once, then with the newest class from the server.
import { addScreens, api, button, during, el, forget, art, go, header, notice, openSaved, render, state, sync } from "./core.js";
import { face, teacherFace } from "./draw.js";
import { language, setLanguage, t } from "./text.js";
import * as learner from "./learner.js";
import * as teacher from "./teacher.js";

const PROBLEMS = { 401: "bad_sign_in", 403: "bad_code", 409: "name_taken", 429: "too_many" };

function signIn() {
  let isNew = false;
  const page = el("main", {});
  const enter = async (path, options) => {
    const slow = setTimeout(() => notice(t("starting")), 2500);
    try {
      await api(path, options);
      await sync();
      if (!state.school) throw new Error("The class did not arrive");
    } finally {
      clearTimeout(slow);
    }
    go("who");
  };
  const draw = () => {
    const name = el("input", { autocomplete: "username", required: true, maxLength: 40 });
    const password = el("input", { type: "password", required: true, minLength: isNew ? 8 : 1, autocomplete: isNew ? "new-password" : "current-password" });
    const code = el("input", { required: isNew, autocomplete: "off" });
    const submit = el("button", { className: "go" }, t(isNew ? "sign_up" : "sign_in"));
    const form = el("form", {
      onsubmit: (event) => {
        event.preventDefault();
        const details = { name: name.value, password: password.value };
        during(submit, () => enter(isNew ? "/sign-up" : "/sign-in", { json: isNew ? { ...details, code: code.value } : details }),
          ({ status }) => t(PROBLEMS[status] ?? "no_net"));
      },
    }, el("label", {}, t("your_name"), name), el("label", {}, t(isNew ? "new_password" : "password"), password),
    isNew ? el("label", {}, t("school_code"), code) : null, submit);
    const demo = button("go", t("try_demo"), () => during(demo, () => enter("/demo", { method: "POST" }),
      ({ status }) => t([403, 429].includes(status) ? "demo_full" : "no_net")), "play");
    page.replaceChildren(el("div", { className: "end" }, el("div", { className: "row" }, art(teacherFace + face(1) + face(3))), el("p", {}, t("one_phone")), demo),
      form, button("plain", t(isNew ? "sign_in" : "sign_up"), () => { isNew = !isNew; draw(); }));
  };
  draw();
  return { parts: [header("chatr"), page], update: null };
}

function who() {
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

addScreens({ sign_in: signIn, who, ...teacher.screens, ...learner.screens });
setLanguage(language);
addEventListener("hashchange", render);
addEventListener("online", () => sync());
document.addEventListener("visibilitychange", () => { if (!document.hidden) sync(); });
navigator.serviceWorker?.register("/sw.js").catch(console.error);
navigator.storage?.persist?.(); // asks the phone not to clear photos that are waiting to be sent

await openSaved();
render();
sync();
