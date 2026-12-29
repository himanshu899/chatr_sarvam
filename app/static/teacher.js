// The teacher's side: scan the pile, settle doubts, see today's groups, and look at each child.
import { activityPath, api, art, button, childOf, during, el, go, header, lessonPath, nameOf, notice, read, readIfPossible, saved, saveScan, state, sync } from "./core.js";
import { openCamera, takePhoto } from "./camera.js";
import * as home from "./home.js";
import { face, icon, LOOKS, picture, topicMap } from "./draw.js";
import { canListen, listen, stopListening, voiceUrl } from "./sound.js";
import { language, spoken, t } from "./text.js";
import { nextStep } from "./tour.js";

const CLASSES = [1, 2, 3, 4, 5, 6, 7, 8];
const SAMPLES = [1, 2, 3, 4];

const nav = (here) => el("nav", {}, [["today", "home"], ["children", "children"], ["teach", "map"]].map(([place, picture]) =>
  el("button", { type: "button", onclick: () => go(place), ...(place === here ? { "aria-current": "page" } : {}) }, art(icon(picture)), t(place))));

function straps() {
  const lines = [];
  if (state.offline) lines.push(t("offline"));
  if (state.waiting.length) lines.push(t(state.limited ? "photos_limit" : "photos_waiting", { n: state.waiting.length }));
  return lines.length ? [el("p", { className: "strap", role: "status" }, lines.join(" "))] : [];
}

const usualClass = () => {
  const levels = state.school.students.map((s) => s.class_level).sort();
  return levels[Math.floor(levels.length / 2)] ?? 3;
};
const classChoice = (level) => el("select", {}, CLASSES.map((n) => el("option", { value: n, selected: n === level }, t("class_n", { n }))));

// A button that listens, then hands over what it heard.
function microphone(onHeard, label = t("speak"), kind = "name") {
  if (!canListen || state.school.teacher.home) return null;
  const control = el("button", { type: "button", className: "mic", "aria-label": label }, art(icon("mic")));
  control.onclick = async () => {
    if (stopListening) return stopListening(true);
    try {
      const text = await listen(kind, (now) => {
        control.classList.toggle("recording", now === "on");
        control.disabled = now === "busy";
        control.replaceChildren(art(icon(now === "on" ? "stop" : "mic")));
      });
      if (text) onHeard(text);
      else if (text === "") notice(t("not_heard"));
    } catch (error) {
      notice(t(error.name === "NotAllowedError" || error.name === "NotFoundError" ? "no_mic" : "no_net"));
    } finally {
      control.classList.remove("recording");
      control.disabled = false;
      control.replaceChildren(art(icon("mic")));
    }
  };
  return control;
}

// ---- Today ----

const groupId = (group) => `${group.skill}/${group.kind}`;

const helpCard = () => (state.school.asks.length ? el("button", { type: "button", className: "card sunny", onclick: () => go("doubts") },
  el("div", { className: "row" }, el("h3", { className: "grow" }, t("need_help", { n: state.school.asks.length })), art(icon("play")))) : null);

// The teacher asks aloud, or taps an example. The next question can follow on from the last answer.
let lastAsked = null; // kept while the app is open: { asked, say, children, language }

function askClass() {
  if (state.offline || state.school.teacher.home || !state.school.students.length) return null;
  const place = el("div", { "aria-live": "polite", className: "talk" });
  const show = ({ asked, say, children }) => place.replaceChildren(
    el("p", { className: "card child" }, asked), el("p", { className: "card sunny" }, say),
    el("div", { className: "two" }, children.map(childOf).filter(Boolean).map((child) => button("plain", child.name, () => go(`child/${child.id}`)))),
    button("plain", t("hear"), () => read(say), "say"));
  const ask = async (asked) => {
    place.replaceChildren(el("p", { className: "card child" }, asked), el("p", { className: "card sunny" }, "…"));
    try {
      const before = lastAsked?.language === language ? [lastAsked.asked, lastAsked.say] : null;
      const reply = await api(`/ask?${new URLSearchParams({ language })}`, { json: { asked: asked.slice(0, 300), before } });
      lastAsked = { asked: asked.slice(0, 300), ...reply, language };
      if (place.isConnected) show(lastAsked);
      else if (location.hash === "#today") dispatchEvent(new Event("hashchange")); // the screen was drawn again meanwhile
      else return;
      readIfPossible(reply.say);
    } catch (error) {
      console.error(error);
      place.replaceChildren(el("p", { className: "card sunny" }, t("no_answer")));
    }
  };
  if (lastAsked?.language === language) show(lastAsked);
  else place.append(...["ask_1", "ask_2", "ask_3"].map((key) => button("plain", t(key), () => ask(t(key)))));
  return el("section", { className: "talk" }, el("div", { className: "row" }, el("h2", { className: "grow" }, t("ask_class")), microphone(ask, t("ask_class"))), place);
}

// What each class is learning now, so the day's groups are seen as steps in a chapter.
const plans = () => [...new Set(state.school.students.map((s) => s.class_level))].sort().filter((level) => state.school.chapters?.some((c) => c.class === level)).map((level) => {
  const chapter = chapterOf(level), goal = goalsOf(level)[0];
  return el("button", { type: "button", className: "card", onclick: () => go(`teach/${level}`) },
    el("p", { className: "soft" }, t(goal ? "class_goal" : "class_n", { n: level })),
    el("div", { className: "row" }, el("h3", { className: "grow" }, chapter ? chapter.topic[language] : goal ? nameOf(goal) : t("pick_chapter")), art(icon("play"))),
    chapter ? bar(t("concepts_learnt"), chapter.skills.filter((skill) => mostKnow(skill, level)).length, chapter.skills.length) : null);
});

function today() {
  const { school } = state;
  const reading = school.scans.filter((scan) => scan.status === "reading").length;
  const failed = school.scans.filter((scan) => scan.status === "failed");
  const better = school.students.filter((s) => s.gains.some((gain) => gain.after > gain.before)).length;
  const compared = school.students.filter((s) => s.gains.length).length;
  const groups = school.groups.map((group) => el("button", { type: "button", className: "card", onclick: () => go(`group/${groupId(group)}`) },
    el("div", { className: "row" }, el("h3", { className: "grow" }, nameOf(group.skill)), el("span", { className: `tag ${group.kind}` }, t(`kind_${group.kind}`))),
    group.leads_to ? el("p", { className: "soft" }, t("needed_for", { skill: nameOf(group.leads_to) })) : null,
    el("div", { className: "row" }, el("span", { className: "faces" }, group.students.slice(0, 5).map((id) => art(face(childOf(id).look)))),
      el("span", { className: "soft" }, t("n_children", { n: group.students.length })))));
  const again = failed.length ? button("plain", `${t("unread", { n: failed.length })}. ${t("read_again")}`, () => during(again, async () => {
    for (const scan of failed) {
      await api(`/scans/${scan.id}/retry?language=${language}`, { method: "POST" })
        .catch((error) => { if (error.status !== 409) throw error; return api(`/scans/${scan.id}/remove`, { method: "POST" }); });
    }
    await sync();
  })) : null;
  return { parts: [
    header(t("today"), { back: "who", lines: () => [t("groups_today"), ...school.groups.map((g) => `${nameOf(g.skill)}. ${g.students.map((id) => childOf(id).name).join(", ")}`)] }),
    ...straps(),
    el("main", {}, nextStep(),
      button("go", t("scan"), () => go("scan"), "camera"),
      reading ? el("p", { className: "card", role: "status" }, t("reading_n", { n: reading })) : null,
      helpCard(),
      again,
      school.found?.length && !reading ? button("plain", t("found"), () => go("found"), "children") : null,
      state.school.teacher.home ? null : [el("h2", {}, t("this_plan")), plans()],
      el("h2", {}, t("groups_today")), groups.length ? groups : el("p", { className: "soft" }, t("no_groups")),
      compared ? el("p", { className: "card" }, t("better", { n: better, all: compared })) : null, askClass()),
    nav("today")] };
}

// ---- What today's pages showed ----

const unclear = (item) => item.doubt !== null || (item.unsure && !item.blank);

const takeAgain = (scanId) => {
  const control = button("plain", t("again"), () => during(control, async () => {
    await api(`/scans/${scanId}/remove`, { method: "POST" });
    go("scan");
    sync();
  }), "camera");
  return control;
};

function found() {
  const pages = state.school.found ?? [];
  const waiting = state.waiting.length + state.school.scans.filter((scan) => scan.status === "reading").length;
  return { parts: [header(t("found"), { back: "today", lines: () => pages.flatMap((page) => [childOf(page.student)?.name, page.mistake?.slip]) }), ...straps(), el("main", {},
    waiting ? el("p", { className: "card", role: "status" }, t("reading_n", { n: waiting })) : null,
    pages.length || waiting ? null : el("p", { className: "soft" }, t("none_found")),
    helpCard(),
    pages.map((page) => {
      if (page.failed) return el("div", { className: "card" }, el("h3", {}, t("too_blurry")), takeAgain(page.scan));
      const child = childOf(page.student);
      const { mistake } = page;
      return el("button", { type: "button", className: "card", onclick: () => go(`page/${page.scan}/${page.student ?? ""}`) },
        el("div", { className: "row" }, child ? art(face(child.look)) : null, el("div", { className: "grow" }, el("h3", {}, child?.name ?? t("no_name")),
          page.all ? el("p", { className: "soft" }, page.right === page.all && !page.unclear ? t("all_right") : t("right_of", { n: page.right, all: page.all })) : page.unclear ? null : el("p", { className: "soft" }, t("no_answers")))),
        page.unclear ? el("p", {}, el("span", { className: "tag unclear" }, t("n_unclear", { n: page.unclear }))) : null,
        mistake ? el("p", { className: "sum small" }, `${mistake.question.replace(/\s*=\s*$/, "")} = `, el("s", {}, mistake.wrote), mistake.right ? ` ${mistake.right}` : "") : null,
        mistake?.slip ? el("div", {}, el("p", { className: "soft" }, t("ai_guess")), el("p", {}, mistake.slip)) : null,
        page.first ? el("p", {}, el("span", { className: "tag start" }, t("learn_first")), " ", nameOf(page.first)) : page.knows ? el("p", {}, el("span", { className: "tag knows" }, t("known")), " ", t("one_slip")) : null,
        el("p", { className: "more" }, t("every_answer"), art(icon("play"))));
    }), button("go", t("see_groups"), () => go("today"))), nav("today")] };
}

// ---- Scanning a pile ----

function scan() {
  const taken = [];
  const video = el("video", { playsInline: true, muted: true });
  const strip = el("div", { className: "strip", role: "status" });
  const count = el("span", {});
  const toast = el("p", { className: "toast", hidden: true });
  const view = el("div", { className: "camera" }, video, toast);
  let close = null, left = false;

  const update = () => {
    count.textContent = t("n_scanned", { n: taken.length });
    const open = taken.filter((id) => !["read", "failed"].includes(state.school.scans.find((s) => s.upload === id)?.status)).length;
    strip.replaceChildren(...(open && !state.offline ? [t("reading_n", { n: open })] : []), ...(taken.length ? [...taken].reverse().map((id, n) => {
      const found = state.school.scans.find((s) => s.upload === id);
      const child = found && childOf(found.student);
      const [look, words] = found?.status === "failed" ? ["doubt", t("again")]
        : found?.status === "read" ? child ? ["", `✓ ${child.name}`] : ["doubt", `? ${found.name || t("no_name")}`] : ["wait", `${taken.length - n} …`];
      return el("span", { className: look }, words);
    }) : [t("scan_hint")]));
    const held = state.waiting.filter((scan) => taken.includes(scan.id)).length;
    if (held && (state.offline || state.limited)) tell(t(state.limited ? "photos_limit" : "photos_waiting", { n: held }));
    else if (toast.dataset.held) toast.hidden = true;
  };
  const tell = (words, ...more) => {
    toast.replaceChildren(words, ...more);
    toast.dataset.held = more.length ? "" : "yes";
    toast.hidden = false;
  };
  const keep = async (photo, sample = 0) => {
    toast.hidden = true;
    taken.push(await saveScan(photo.blob, sample));
    update();
  };
  // Only a photo from this screen's camera can be refused, because the page is still there to take again.
  const snap = async () => {
    const photo = await takePhoto(video);
    if (!photo.problem) return keep(photo);
    const anyway = button("plain", t("use_anyway"), () => during(anyway, () => keep(photo), notSaved));
    tell(t(photo.problem), anyway);
    navigator.vibrate?.(200);
  };
  const notSaved = (error) => t(error.name === "QuotaExceededError" ? "phone_full" : "photo_failed");
  const picker = (options) => {
    const files = el("input", { type: "file", accept: "image/*", className: "file", ...options, onchange: async () => {
      const chosen = [...files.files];
      let failed = 0;
      for (const file of chosen) {
        try {
          await keep(await takePhoto(file));
        } catch (error) {
          console.error(error);
          failed++;
          notice(notSaved(error));
        }
      }
      files.value = ""; // only now, because some phones take the photos back
      if (failed && chosen.length > 1) notice(t("photos_failed", { n: failed }));
    } });
    return files;
  };
  const gallery = picker({ multiple: true });
  const phoneCamera = picker({ capture: "environment" }); // the phone's own camera, for when this screen may not use it
  const shoot = el("button", { type: "button", className: "shoot", disabled: true, "aria-label": t("take_photo"), onclick: () => {
    if (!close) return phoneCamera.click();
    view.classList.remove("flash");
    void view.offsetWidth; // starts the flash again
    view.classList.add("flash");
    during(shoot, snap, notSaved);
  } });
  const samples = state.school.teacher.demo ? button("plain", t("sample_pages"), () => during(samples, async () => {
    for (const n of SAMPLES) await keep(await takePhoto(await (await fetch(`/samples/${n}.jpg`)).blob()), n);
  })) : null;
  const ask = el("p", { className: "ask" }, t("scan_help"));
  view.append(ask);
  (async () => {
    try {
      const stop = await openCamera(video);
      if (left) return stop();
      close = stop;
      ask.remove();
    } catch (error) {
      console.error(error);
      ask.textContent = t("no_camera");
    }
    shoot.disabled = false;
  })();
  update();
  return { update, leave: () => { left = true; close?.(); }, parts: [
    header(t("scan_title"), { back: "today", look: "dark", lines: () => [t("scan_help")] }), view,
    el("div", { className: "sources" }, el("label", { className: "plain button" }, art(icon("picture")), t("choose_photos"), gallery), samples, phoneCamera), strip,
    el("div", { className: "shutter" }, count, shoot, button("plain", t("finish"), () => go(unnamed().length ? "doubts" : taken.length || state.school.found?.length ? "found" : "today")))] };
}

// ---- Doubts, one at a time ----

const skipped = new Set();
const askId = (ask) => `${ask.kind}-${ask.scan}-${ask.item ?? ""}`;

const unnamed = () => state.school.asks.filter((ask) => ask.kind === "name" && !skipped.has(askId(ask)));

function pagePhoto(scanId, y) {
  const image = el("img", { src: `/api/scans/${scanId}/photo`, alt: "" });
  const box = el("div", { className: "photo", tabIndex: 0 }, image);
  image.onload = () => { box.scrollTop = y === undefined ? 0 : image.offsetHeight * y / 100 - box.offsetHeight / 2; };
  image.onclick = (event) => { // a tap makes that part of the page larger
    const across = event.offsetX / image.offsetWidth, down = event.offsetY / image.offsetHeight;
    box.classList.toggle("big");
    box.scrollTo(across * image.offsetWidth - box.offsetWidth / 2, down * image.offsetHeight - box.offsetHeight / 2);
  };
  image.onerror = () => box.replaceWith(el("p", { className: "soft" }, t(state.offline ? "offline" : "photo_gone")));
  return box;
}

function doubts() {
  const names = unnamed();
  const left = [...names, ...state.school.asks.filter((ask) => ask.kind !== "name" && !skipped.has(askId(ask)))];
  const ask = left[0];
  if (!ask) {
    return { parts: [header(t("your_help"), { back: "today" }), el("main", {}, el("div", { className: "end" },
      el("h2", {}, t("all_checked")), el("p", { className: "big" }, String(state.school.marked)), el("p", {}, t("answers_marked")),
      state.school.found?.length ? button("go", t("found"), () => go("found")) : null, button(state.school.found?.length ? "plain" : "go", t("see_groups"), () => go("today"))))] };
  }
  // Once every page has a name its result is shown, and the smaller questions can wait.
  const onward = () => go(unnamed().length || (ask.kind !== "name" && left.length > 1) ? "doubts" : "found");
  const settle = (path, json) => async (event) => during(event.currentTarget, async () => {
    await api(`/scans/${ask.scan}/${path}`, json ? { json } : { method: "POST" });
    state.school.asks = state.school.asks.filter((other) => (path === "settle" || path === "whose" ? askId(other) !== askId(ask) : other.scan !== ask.scan));
    if (path === "whose") await sync(); // the page's other doubts now have a name
    onward();
    if (path !== "whose") sync();
  });
  const skip = button("plain", t("cant_tell"), () => { skipped.add(askId(ask)); onward(); });
  const choice = (label, path, json, look = "") => el("button", { type: "button", className: `answer ${look}`, onclick: settle(path, json) }, label || t("blank"));
  const child = childOf(ask.student)?.name || ask.name || t("the_child");
  let title, parts;
  if (ask.kind === "name") {
    title = t("whose");
    const name = el("input", { "aria-label": t("add_children") });
    const level = classChoice(usualClass());
    const addNew = button("go", ask.name ? t("add_name", { name: ask.name }) : t("add"), () => {
      const chosen = ask.name || name.value.trim();
      if (chosen) settle("whose", { new_name: chosen, class_level: Number(level.value) })({ currentTarget: addNew }); else name.focus();
    }, "add");
    const adding = [ask.name ? null : el("h2", {}, t("add_children")), ask.name ? null : el("div", { className: "field" }, name, microphone((text) => { name.value = text; })), level, addNew];
    parts = [ask.name ? el("p", {}, t("name_written", { name: ask.name })) : null, ...(ask.name ? adding : []),
      el("div", { className: "pick" }, state.school.students.map((s) => el("button", { type: "button", onclick: settle("whose", { student_id: s.id }) }, art(face(s.look)), s.name))),
      ...(ask.name ? [] : adding), skip];
  } else if (ask.kind === "mark") {
    title = t("is_right");
    parts = [el("p", { className: "sum" }, ask.question), el("p", { className: "sum" }, ask.options[0]),
      el("div", { className: "two" }, choice(t("right"), "settle", { item: ask.item, correct: true }, "yes"), choice(t("wrong"), "settle", { item: ask.item, correct: false }, "no")), skip];
  } else {
    title = t("wrote_what", { name: child });
    const other = el("input", { "aria-label": t("something_else") });
    const form = el("form", { hidden: true, onsubmit: (event) => {
      event.preventDefault();
      settle("settle", { item: ask.item, wrote: other.value })({ currentTarget: event.submitter });
    } }, el("div", { className: "field" }, other, el("button", { className: "mic", "aria-label": t("next") }, "✓")));
    parts = [el("p", { className: "sum" }, ask.question),
      el("div", { className: "two" }, ask.options.map((option) => choice(option, "settle", { item: ask.item, wrote: option }))),
      button("plain", t("something_else"), () => { form.hidden = false; other.focus(); }), form,
      button("plain", t("cant_tell"), settle("settle", { item: ask.item, wrote: null }))];
  }
  return { update: null, parts: [header(t("your_help"), { back: "today", lines: () => [title, ask.question] }), el("main", {},
    el("p", { className: "soft" }, t("others_done", { n: left.length })), pagePhoto(ask.scan, ["answer", "mark"].includes(ask.kind) ? ask.y : undefined),
    el("h2", {}, title), ...parts.filter(Boolean))] };
}

// ---- A group to teach ----

function group(skill, kind) {
  const found = state.school.groups.find((g) => g.skill === skill && g.kind === kind);
  if (!found) return today();
  const box = el("div", { className: "card" }, el("p", { className: "soft" }, t("preparing")));
  let lines = [];
  const load = async () => {
    try {
      const plan = await saved(activityPath(found));
      lines = [plan.why, ...plan.do];
      box.replaceChildren(el("h2", {}, t("why_wrong")), el("p", {}, plan.why), el("h2", {}, t("do_this")), el("ol", {}, plan.do.map((step) => el("li", {}, step))),
        button("plain", t("hear_steps"), () => read(...lines), "say"));
    } catch (error) {
      console.error(error);
      box.replaceChildren(el("p", {}, t("needs_internet")), button("plain", t("try_again"), load));
    }
  };
  load();
  return { update: null, parts: [header(nameOf(skill), { back: "today", lines: () => lines }), ...straps(), el("main", {},
    el("div", { className: "pick" }, found.students.map((id) => el("button", { type: "button", onclick: () => go(`child/${id}`) }, art(face(childOf(id).look)), childOf(id).name))),
    button("go", t("start_lessons"), () => go(`pick/${groupId(found)}`), "play"), box), nav("today")] };
}

// ---- Children ----

function children() {
  return { parts: [header(t("children"), { back: "who" }), ...straps(), el("main", {}, button("go", t("add_children"), () => go("add"), "add"),
    state.school.students.map((s) => el("button", { type: "button", className: "card", onclick: () => go(`child/${s.id}`) }, el("div", { className: "row" },
      art(face(s.look)), el("div", { className: "grow" }, el("h3", {}, s.name), el("p", { className: "soft" }, s.next ? nameOf(s.next.skill) : t("all_known"))))))), nav("children")] };
}

function add() {
  const names = el("textarea", { rows: 6, required: true });
  const level = classChoice(usualClass());
  const submit = button("go", t("add"), () => during(submit, async () => {
    const list = names.value.split(/[\n,]/).map((name) => name.trim()).filter(Boolean);
    if (!list.length) return names.focus();
    await api("/students", { json: { names: list, class_level: Number(level.value) } });
    await sync();
    go("children");
  }), "add");
  return { update: null, parts: [header(t("add_children"), { back: "children", lines: () => [t("one_name")] }), el("main", {},
    state.school.teacher.demo ? el("p", { className: "card sunny" }, t("demo_note")) : null,
    el("label", { htmlFor: "names" }, t("one_name")), el("div", { className: "field" }, Object.assign(names, { id: "names" }),
      microphone((text) => { names.value = `${names.value.trim()}\n${text}`.trim(); })), el("label", {}, t("class"), level), submit)] };
}

const bar = (label, right, all) => el("div", {}, el("div", { className: "row" }, el("span", { className: "grow" }, label), el("b", {}, `${right}/${all}`)),
  el("div", { className: "progress" }, el("i", { style: `width: ${100 * right / all}%` })));

// Sends the parents a spoken note, because many cannot read one.
async function tellParents(student) {
  const text = t("parent_text", { name: student.name, skill: nameOf(student.next.skill) });
  const sound = await fetch(voiceUrl(spoken(text))).then((r) => (r.ok ? r.blob() : null)).catch(() => null);
  const files = sound ? [new File([sound], `${student.id}.mp3`, { type: "audio/mpeg" })] : [];
  try {
    if (files.length && navigator.canShare?.({ files })) await navigator.share({ files, text });
    else if (navigator.share) await navigator.share({ text });
    else window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, "_blank", "noopener");
  } catch (error) {
    if (error.name !== "AbortError") throw error;
  }
}

function child(id) {
  const student = childOf(id);
  if (!student) return state.school.teacher.home ? home.family() : children();
  const isHome = state.school.teacher.home;
  const looks = el("div", { className: "pick", hidden: true }, Array.from({ length: LOOKS }, (_, look) => {
    const one = el("button", { type: "button", "aria-label": `${look + 1}`, onclick: () => during(one, async () => {
      await api(`/students/${student.id}`, { json: { look } });
      looks.hidden = true;
      await sync();
    }) }, art(face(look)));
    return one;
  }));
  const level = Object.assign(classChoice(student.class_level), { ariaLabel: t("class"), onchange: () => during(level, async () => {
    await api(`/students/${student.id}`, { json: { class_level: Number(level.value) } });
    level.blur();
    await sync();
  }) });
  const parents = button("plain", t("parent_note"), () => during(parents, () => tellParents(student)), "send");
  const steps = student.path.map(([skill, when], n) => el("div", { className: "step" }, el("span", { className: `dot ${when}` }, when === "known" ? "✓" : String(n + 1)),
    el("div", {}, nameOf(skill), " ", when === "now" ? el("span", { className: "tag start" }, t(student.next.kind === "check" ? "now_check" : "now_teach"))
      : el("span", { className: "tag" }, t(when)))));
  return { parts: [header(student.name, { back: isHome ? "parents" : "children", lines: () => [student.name, student.next ? nameOf(student.next.skill) : t("all_known"), ...(student.thinks ?? []).map((one) => one.slip)] }), ...straps(), el("main", {},
    el("div", { className: "row" }, art(face(student.look)), el("div", { className: "grow", style: "display: grid; gap: 8px" }, level,
      button("plain", t("change_picture"), () => { looks.hidden = !looks.hidden; }))), looks,
    student.next ? el("div", { className: "card" }, el("h2", {}, t("needs_first")), steps) : el("p", { className: "card" }, t("all_known")),
    student.thinks?.length ? el("div", { className: "card" }, el("h2", {}, t("how_thinks")), student.thinks.map(({ skill, slip }) =>
      el("div", {}, el("h3", {}, nameOf(skill), " ", student.states[skill] === "known" ? el("span", { className: "tag knows" }, t("known")) : null), el("p", {}, slip)))) : null,
    student.next ? button("go", t("five_minutes"), () => go(`lesson/${student.id}`), "play") : null,
    el("div", { className: "card" }, el("h2", {}, t("helping")), student.gains.length ? student.gains.map((gain) => el("div", { className: "card" }, el("h3", {}, nameOf(gain.skill)),
      bar(t("first_time"), gain.before, gain.size), bar(t("latest"), gain.after, gain.size))) : el("p", { className: "soft" }, t("not_yet"))),
    !isHome && student.page ? button("plain", t("last_page"), () => go(`page/${student.page}/${student.id}`)) : null,
    !isHome && student.next ? parents : null), isHome ? null : nav("children")].filter(Boolean) };
}

function page(scanId, studentId) {
  const list = el("ul", { className: "marks" }, el("li", {}, "…"));
  const draw = (answers) => {
    const settle = (control, item, json) => during(control, async () => {
      answers[item] = await api(`/scans/${scanId}/settle`, { json: { item, ...json } });
      draw(answers);
      sync();
    });
    // The unclear answers come first, because only the teacher can settle them.
    const order = answers.map((_, n) => n).sort((a, b) => unclear(answers[b]) - unclear(answers[a]));
    list.replaceChildren(...order.map((n) => {
      const item = answers[n];
      if (item.doubt !== null) {
        return el("li", { className: "card sunny" }, el("p", {}, item.question), el("p", { className: "soft" }, t("wrote_what", { name: childOf(studentId)?.name ?? t("the_child") })),
          el("div", { className: "two" }, [...new Set([item.wrote, item.doubt])].map((option) => {
            const one = el("button", { type: "button", className: "plain", onclick: () => settle(one, n, { wrote: option || null }) }, option || t("blank"));
            return one;
          })));
      }
      const mark = (right, look) => {
        const one = el("button", { type: "button", className: `mark ${look}`, "aria-label": t(right ? "right" : "wrong"), onclick: () => settle(one, n, { correct: item.unsure ? right : !item.correct }) }, right ? "✓" : "✗");
        return one;
      };
      return el("li", { className: `card${unclear(item) ? " sunny" : ""}` }, el("div", { className: "row" }, el("div", { className: "grow" }, el("p", {}, `${item.question} `, el("b", {}, item.wrote || t("blank"))),
        unclear(item) ? el("p", { className: "soft" }, t("is_right")) : item.correct || !item.right ? null : el("p", { className: "soft" }, t("should_be", { answer: item.right }))),
        item.blank ? null : unclear(item) ? [mark(true, "yes"), mark(false, "")] : mark(item.correct, item.correct ? "yes" : "")));
    }));
  };
  api(`/scans/${scanId}`).then((scan) => draw(scan.answers)).catch(() => list.replaceChildren(el("li", {}, t("no_net"))));
  // A page that was matched to the wrong child can be moved.
  const others = el("div", { className: "pick", hidden: true }, state.school.students.filter((s) => s.id !== Number(studentId)).map((s) => {
    const one = el("button", { type: "button", onclick: () => during(one, async () => {
      await api(`/scans/${scanId}/whose`, { json: { student_id: s.id } });
      await sync();
      go(result ? `page/${scanId}/${s.id}` : `child/${s.id}`);
    }) }, art(face(s.look)), s.name);
    return one;
  }));
  const child = childOf(studentId), result = state.school.found?.find((one) => one.scan === Number(scanId));
  return { update: null, parts: [header(child?.name ?? t("no_name"), { back: result ? "found" : `child/${studentId}` }),
    el("main", {}, pagePhoto(scanId), result?.hard ? el("div", { className: "card" }, el("h3", {}, t("hard_page")), takeAgain(scanId)) : null, button("plain", t(child ? "wrong_child" : "whose"), () => { others.hidden = !others.hidden; }), others,
      el("p", { className: "soft" }, t("tap_to_change")), list)] };
}

// ---- Any topic ----

function teach(level = usualClass()) {
  level = Number(level);
  const { school } = state;
  const topic = el("input", { maxLength: 100, placeholder: t("any_topic"), "aria-label": t("what_topic") });
  const pickClass = Object.assign(classChoice(level), { onchange: () => go(`teach/${pickClass.value}`) });
  const working = el("p", { className: "card", role: "status", hidden: true }, t("mapping"));
  const choose = async (control, name) => {
    working.hidden = false;
    await during(control, async () => {
      await api("/topics", { json: { topic: name, class_level: level } });
      await sync();
      document.activeElement?.blur();
      go(`teach/${level}`);
    }, ({ status }) => t({ 429: "demo_full", 502: "topic_failed" }[status] ?? "no_net"));
    working.hidden = true;
  };
  const submit = el("button", { className: "plain" }, art(icon("map")), t("map_it"));
  const form = el("form", { onsubmit: (event) => {
    event.preventDefault();
    if (topic.value.trim().length > 1) choose(submit, topic.value.trim());
  } }, el("h2", {}, t("other_topic")), el("div", { className: "field" }, topic, microphone((text) => { topic.value = text; })), submit);

  const goals = goalsOf(level), chapter = chapterOf(level);
  const chapters = (school.chapters ?? []).filter((c) => c.class === level);
  const goal = goals[0];
  const teachChapter = (control, number) => during(control, async () => {
    await api(`/chapter?${new URLSearchParams({ language })}`, { json: { chapter: number, class_level: level } });
    await sync();
    go(`teach/${level}`);
    document.querySelector("main").scrollTo(0, 0);
  });
  const stop = button("plain", t(chapter ? "remove_chapter" : "remove_topic"), () => during(stop, async () => {
    await api("/goals/remove", { json: { class_level: level } });
    await sync();
    go(`teach/${level}`);
    notice(t("removed"));
  }));
  let now = null;
  if (chapter) {
    const learnt = chapter.skills.filter((skill) => mostKnow(skill, level)).length;
    const first = chapter.skills.find((skill) => !mostKnow(skill, level));
    const before = [...new Set(chapter.skills.flatMap((skill) => school.skills[skill].needs))]
      .filter((skill) => school.skills[skill] && !chapter.skills.includes(skill) && !mostKnow(skill, level)).slice(0, 3);
    const after = chapters.find((c) => c.chapter === chapter.chapter + 1);
    const following = after && button("go", `${t("next_chapter")}: ${after.topic[language]}`, () => teachChapter(following, after.chapter), "play");
    now = el("section", { className: "card" }, el("p", { className: "soft" }, t("class_goal", { n: level })), el("h2", {}, chapter.topic[language]),
      el("p", { className: "soft" }, `${bookName(chapter)}. Maths Mela, NCERT`),
      bar(t("concepts_learnt"), learnt, chapter.skills.length),
      before.length ? [el("h3", {}, t("before_chapter")), before.map((skill) => concept(skill, level, "•"))] : null,
      el("h3", {}, t("in_chapter")), chapter.skills.map((skill, n) => concept(skill, level, String(n + 1), chapter.pages[skill], skill === first)),
      first ? null : following, stop);
  } else if (goal) {
    const known = (skill) => mostKnow(skill, level);
    const stateOf = (skill) => (known(skill) ? "known" : school.skills[skill].needs.every((need) => !school.skills[need] || known(need)) ? "now" : "later");
    now = el("section", { className: "card" }, el("p", { className: "soft" }, t("class_goal", { n: level })), el("h2", {}, nameOf(goal)),
      art(topicMap(goal, school.skills, nameOf, stateOf)),
      el("div", { className: "row" }, el("span", { className: "tag knows" }, t("most_know")), el("span", { className: "tag start" }, t("start_here")), el("span", { className: "tag" }, t("later"))), stop);
  }
  // Chapters stand together by what they are about, because the book moves between numbers, shapes and measuring.
  const areas = AREAS.map((area) => [area, chapters.filter((c) => c.area === area)]).filter(([, found]) => found.length).map(([area, found]) =>
    el("details", { className: "card area" }, el("summary", {}, el("h3", { className: "grow" }, t(`area_${area}`)), el("span", { className: "tag" }, t("n_chapters", { n: found.length }))),
      found.map((c) => {
        const one = el("button", { type: "button", className: "plain chapter", disabled: c === chapter, onclick: () => teachChapter(one, c.chapter) },
          el("span", { className: "grow" }, c.topic[language], el("small", { className: "soft" }, bookName(c))), c === chapter ? el("span", { className: "tag start" }, t("now")) : null);
        return one;
      })));
  const ready = chapters.length ? [] : Object.keys(school.skills).filter((skill) => school.skills[skill].level === level && skill !== goal).slice(0, 8).map((skill) => {
    const one = button("plain", nameOf(skill), () => choose(one, skill));
    return one;
  });
  return { parts: [header(t("teach"), { back: "who", lines: () => [t("what_topic"), t("any_topic")] }), ...straps(), el("main", {}, pickClass, working, now,
    areas.length ? el("h2", {}, t(chapter ? "other_chapter" : "pick_chapter")) : null, areas, form, ready), nav("teach")] };
}

const AREAS = ["numbers", "add", "times", "fractions", "shapes", "measures", "data"];
const goalsOf = (level) => state.school.goals.filter((g) => g.class_level === level).map((g) => g.skill);
const chapterOf = (level) => (state.school.chapters ?? []).find((c) => {
  const goals = goalsOf(level);
  return c.class === level && c.skills.length === goals.length && c.skills.every((skill) => goals.includes(skill));
});
const bookName = (c) => `${t("chapter_n", { n: c.chapter })}. ${c.title}`;
const inClass = (level) => state.school.students.filter((s) => s.class_level === level);
const knowing = (skill, level) => inClass(level).filter((s) => s.states[skill] === "known");
const mostKnow = (skill, level) => knowing(skill, level).length * 2 > inClass(level).length;

// One line of a chapter: tap it to see how to teach that concept and who needs it.
function concept(skill, level, sign, page, first) {
  const all = inClass(level).length, known = mostKnow(skill, level);
  return el("button", { type: "button", className: "step", onclick: () => go(`concept/${skill}/${level}`) },
    el("span", { className: `dot ${known ? "known" : first ? "now" : ""}` }, known ? "✓" : sign),
    el("span", {}, nameOf(skill), el("small", { className: "soft" }, [page && t("book_page", { n: page }), all && t("n_know", { n: knowing(skill, level).length, all })].filter(Boolean).join(" · "))),
    first ? el("span", { className: "tag start" }, t("start_here")) : art(icon("play")));
}

// What a concept is built on, how to teach it, and which children need it.
function conceptPage(skill, level) {
  level = Number(level);
  const body = state.school.skills[skill];
  if (!body) return teach();
  const page = chapterOf(level)?.pages[skill];
  const needs = body.needs.filter((need) => state.school.skills[need]);
  const known = knowing(skill, level), others = inClass(level).filter((s) => !known.includes(s));
  const box = el("div", { className: "card" }, el("p", { className: "soft" }, t("preparing")));
  let lines = [];
  const load = async () => {
    try {
      const { explain } = await saved(lessonPath(skill));
      lines = explain.map((slide) => slide.say);
      box.replaceChildren(el("h2", {}, t("how_teach")), ...explain.map((slide) => el("div", { className: "slide" }, art(picture(slide.picture)), slide.show ? el("p", { className: "sum" }, slide.show) : "", el("p", {}, slide.say))),
        button("plain", t("hear"), () => read(...lines), "say"));
    } catch (error) {
      console.error(error);
      box.replaceChildren(el("p", {}, t("needs_internet")), button("plain", t("try_again"), load));
    }
  };
  load();
  const faces = (students, place) => el("div", { className: "pick" }, students.map((s) => el("button", { type: "button", onclick: () => go(place(s)) }, art(face(s.look)), s.name)));
  return { update: null, parts: [header(nameOf(skill), { back: `teach/${level}`, lines: () => [nameOf(skill), ...lines] }), ...straps(), el("main", {},
    page ? el("p", { className: "soft" }, `${bookName(chapterOf(level))}, ${t("book_page", { n: page })}`) : null,
    needs.length ? el("div", { className: "card" }, el("h2", {}, t("built_on")), needs.map((need) => concept(need, level, "•"))) : null, box,
    others.length ? el("div", { className: "card" }, el("h2", {}, t("give_lesson")), faces(others, (s) => `lesson/${s.id}/${skill}`)) : null,
    known.length ? el("div", { className: "card" }, el("h2", {}, t("they_know")), faces(known, (s) => `child/${s.id}`)) : null), nav("teach")] };
}

// A home has only the child's own page.
const inSchool = (screen) => (...rest) => (state.school.teacher.home ? home.family() : screen(...rest));
export const screens = { child, ...Object.fromEntries(Object.entries({ today, found, scan, doubts, group, children, add, page, teach, concept: conceptPage })
  .map(([name, screen]) => [name, inSchool(screen)])) };
