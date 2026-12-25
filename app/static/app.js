import { LANGUAGES, language, setLanguage, spoken, t, topic } from "./text.js";
import { addPhoto, limited, removePhoto, sendPhotos, setOwner, waitingPhotos } from "./queue.js";

const main = document.getElementById("main");
const notice = document.getElementById("notice");
const back = document.getElementById("back");
const listen = document.getElementById("listen");
const picker = document.getElementById("language");
let draft = null; // answers being checked, kept while the language changes
let isDemo = false;
let reopen = null; // shows the current screen again, for example in a new language
let screen = 0; // goes up on every screen change, so late replies are ignored

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((child) => child != null));
  return node;
}

async function api(path, options = {}) {
  if (options.json) {
    options = { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(options.json) };
  }
  const response = await fetch("/api" + path, options);
  if (!response.ok) throw Object.assign(new Error(`HTTP ${response.status}`), { status: response.status });
  return response.json();
}

function warn(text) {
  notice.textContent = text;
  notice.hidden = !text;
}

// Run a tap's work once at a time, and tell the teacher if it fails.
async function during(button, message, work) {
  button.disabled = true;
  warn("");
  try {
    await work();
  } catch (error) {
    console.error(error);
    if (error.status === 401) go(signInScreen);
    else warn(typeof message === "function" ? message(error) : message);
  } finally {
    button.disabled = false;
  }
}

const player = new Audio();

async function say(text) {
  warn("");
  player.src = `/api/voice?${new URLSearchParams({ language, text })}`;
  try {
    await player.play();
  } catch (error) {
    if (error.name !== "AbortError") warn(t("no_voice")); // AbortError: another recording was started
  }
}

const speaker = (text) => el("button", { type: "button", className: "speak", ariaLabel: t("listen"), onclick: () => say(text) }, "🔊");

// Speak instead of typing. The words go into the box, where the teacher can check and change them.
const SPEECH = ["audio/webm", "audio/mp4", "audio/ogg"].find((type) => window.MediaRecorder?.isTypeSupported(type));
let stopRecording = null; // ends the recording in progress, if there is one

// Speech recognition can invent a word for silence, so a silent recording is never sent.
async function isSilent(recording) {
  const context = new AudioContext();
  try {
    const sound = (await context.decodeAudioData(await recording.arrayBuffer())).getChannelData(0);
    return !sound.some((level) => Math.abs(level) > 0.02);
  } catch {
    return false; // this phone cannot check
  } finally {
    context.close();
  }
}

// Resolves with the recording when the teacher taps again or 10 seconds pass, or null if they leave the screen.
function record(microphone) {
  return new Promise((done) => {
    const recorder = new MediaRecorder(microphone, { mimeType: SPEECH, audioBitsPerSecond: 32000 });
    const parts = [];
    let keep = true;
    const timer = setTimeout(() => stopRecording(true), 10000);
    recorder.ondataavailable = (event) => parts.push(event.data);
    recorder.onstop = () => {
      microphone.getTracks().forEach((track) => track.stop());
      done(keep ? new Blob(parts, { type: SPEECH }) : null);
    };
    stopRecording = (wanted) => {
      clearTimeout(timer);
      stopRecording = null;
      keep = wanted;
      recorder.stop();
    };
    recorder.start();
  });
}

function withMic(input, kind) {
  if (!SPEECH || !navigator.mediaDevices) return input;
  const button = el("button", { type: "button", className: "speak" });
  const draw = (icon, label) => Object.assign(button, { textContent: icon, ariaLabel: t(label) });
  draw("🎤", "speak");
  button.onclick = async () => {
    if (button.classList.contains("recording")) return stopRecording?.(true);
    stopRecording?.(false);
    player.pause();
    warn("");
    const mine = screen;
    button.disabled = true;
    try {
      const microphone = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => null);
      if (!microphone) return warn(t("no_mic"));
      if (mine !== screen || stopRecording) return microphone.getTracks().forEach((track) => track.stop());
      button.disabled = false;
      button.classList.add("recording");
      draw("⏹", "stop");
      const recording = await record(microphone);
      button.classList.remove("recording");
      button.disabled = true;
      draw("…", "speak");
      if (!recording) return;
      const { text } = await isSilent(recording) ? { text: "" }
        : await api(`/hear?${new URLSearchParams({ language, kind })}`, { method: "POST", headers: { "Content-Type": SPEECH }, body: recording });
      if (mine !== screen) return;
      if (!text) return warn(t("not_heard"));
      input.value = text.slice(0, input.maxLength > 0 ? input.maxLength : undefined);
      input.dispatchEvent(new Event("change"));
    } catch (error) {
      console.error(error);
      if (mine === screen) warn(t("no_hearing"));
    } finally {
      button.disabled = false;
      button.classList.remove("recording");
      draw("🎤", "speak");
    }
  };
  return el("div", { className: "with-mic" }, input, button);
}

function open(title, goBack, help, ...content) {
  player.pause();
  stopRecording?.(false);
  listen.textContent = `🔊 ${t("listen")}`;
  listen.hidden = !help; // voice needs an account
  listen.onclick = () => say(help);
  back.ariaLabel = t("back");
  document.getElementById("title").textContent = title;
  back.hidden = !goBack;
  back.onclick = goBack && (() => go(goBack));
  main.replaceChildren(...content.filter((part) => part != null));
  window.scrollTo(0, 0);
}

async function go(show, ...args) {
  const mine = ++screen;
  if (show !== pageScreen) draft = null;
  reopen = () => go(show, ...args);
  warn("");
  try {
    await show(() => mine === screen, ...args);
  } catch (error) {
    console.error(error);
    if (mine !== screen) return;
    if (error.status === 401) go(signInScreen);
    else warn(t("no_load"));
  }
}

// Forget the last teacher's class before anyone else uses this phone.
async function forgetClass() {
  setOwner(null);
  await window.caches?.delete("people-1");
}

async function start(current) {
  const teacher = await api("/me");
  setOwner(teacher.id);
  isDemo = teacher.demo;
  if (!current()) return;
  sendQuietly();
  await go(classScreen);
}

async function signInScreen(current, isNew = false) {
  await forgetClass();
  if (!current()) return;
  const name = el("input", { required: true, maxLength: 40, autocomplete: "username" });
  const password = el("input", { type: "password", required: true, minLength: isNew ? 8 : 1, maxLength: 200,
    autocomplete: isNew ? "new-password" : "current-password" });
  const code = el("input", { required: true, maxLength: 100, autocomplete: "off" });
  const send = el("button", { className: "main" }, t(isNew ? "sign_up" : "sign_in"));
  const form = el("form", {}, el("label", {}, t("teacher_name"), name),
    el("label", {}, t(isNew ? "new_password" : "password"), password),
    isNew ? el("label", {}, t("school_code"), code) : null, send);
  const problem = ({ status }) => t(status === 409 ? "name_taken" : status === 429 ? "too_many"
    : status === 403 ? (isNew ? "bad_code" : "bad_sign_in") : "no_load");
  form.onsubmit = (event) => {
    event.preventDefault();
    during(send, problem, async () => {
      const details = { name: name.value, password: password.value };
      await api(isNew ? "/sign-up" : "/sign-in", { json: isNew ? { ...details, code: code.value } : details });
      await go(start);
    });
  };
  const demo = el("button", { type: "button" }, t("try_demo"));
  demo.onclick = () => during(demo, ({ status }) => t(status === 429 || status === 403 ? "demo_full" : "no_load"), async () => {
    await api("/demo", { method: "POST" });
    await go(start);
  });
  open(t(isNew ? "sign_up" : "sign_in"), isNew ? signInScreen : null, null, form,
    isNew ? null : el("p", {}, el("button", { type: "button", onclick: () => go(signInScreen, true) }, t("sign_up"))),
    el("p", { className: "muted" }, t("help_sign_in")), isNew ? null : el("p", {}, demo));
}

async function classScreen(current) {
  const students = await api("/students");
  if (!current()) return;
  const name = el("input", { placeholder: t("child_name"), required: true, maxLength: 60, ariaLabel: t("child_name") });
  const level = el("select", { ariaLabel: t("class") }, ...[3, 4, 5].map((n) => el("option", { value: n }, t("class_n", { n }))));
  const add = el("button", { className: "main" }, t("add_child"));
  const form = el("form", {}, withMic(name, "name"), level, add);
  form.onsubmit = (event) => {
    event.preventDefault();
    during(add, t("no_save"), async () => {
      await api("/students", { json: { name: name.value, class_level: Number(level.value) } });
      go(classScreen);
    });
  };
  const leave = el("button", { type: "button" }, t("sign_out"));
  leave.onclick = () => during(leave, t("no_load"), async () => {
    const waiting = (await waitingPhotos()).length;
    await api("/sign-out", { method: "POST" });
    await go(signInScreen);
    if (waiting) warn(t("waiting_sign_out", { n: waiting }));
  });
  const list = el("ul", { className: "list" }, ...students.map((student) =>
    el("li", {}, el("button", { onclick: () => go(studentScreen, student.id) },
      student.name, el("span", { className: "muted" }, t("class_n", { n: student.class_level }))))));
  open(t("my_class"), null, t("help_class"),
    isDemo ? el("p", { className: "card" }, t("demo_note")) : null,
    students.length ? el("p", {}, el("button", { onclick: () => go(progressScreen) }, `📈 ${t("class_progress")}`)) : null,
    students.length ? list : el("p", { className: "muted" }, t("first_child")),
    el("h2", {}, t("add_a_child")), form, el("p", {}, leave));
}

async function progressScreen(current) {
  const topics = await api("/progress");
  if (!current()) return;
  const people = (key, names) => (names.length ? el("div", { className: "muted" }, t(key, { names: names.join(", ") })) : null);
  open(t("class_progress"), classScreen, t("help_progress"),
    topics.length ? null : el("p", {}, t("no_progress")),
    el("ul", { className: "list" }, ...topics.map((item) => el("li", { className: "card" },
      el("strong", {}, topic(item.id)),
      item.measured ? el("div", {}, t("class_score", { before: item.before, after: item.after, n: item.measured })) : null,
      people("needs_help", item.weak), people("have_learnt", item.learnt)))));
}

// A phone photo can be 5 MB. This keeps writing readable at a fraction of the data.
async function shrink(file) {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, 2000 / Math.max(image.width, image.height));
  const canvas = el("canvas", { width: Math.round(image.width * scale), height: Math.round(image.height * scale) });
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((done, fail) =>
    canvas.toBlob((blob) => (blob ? done(blob) : fail(new Error("Could not shrink the photo"))), "image/jpeg", 0.85));
}

async function studentScreen(current, id) {
  const [student, waiting] = await Promise.all([api(`/students/${id}`), waitingPhotos(id)]);
  if (!current()) return;

  const file = el("input", { type: "file", accept: "image/*", className: "file" });
  const upload = el("label", { className: "button main" }, "📷 ", t("add_photo"), file);
  const send = (button, getPhoto) => during(button, t("no_photo"), async () => {
    const photo = await addPhoto(id, await shrink(await getPhoto()));
    const page = (await sendPhotos())[photo];
    if (!current()) return;
    if (page) return go(pageScreen, page, id);
    await go(studentScreen, id);
    if ((await waitingPhotos(id)).some((p) => p.id === photo && !p.refused)) warn(t(limited ? (isDemo ? "demo_full" : "too_many_photos") : "saved_offline"));
  });
  file.onchange = () => file.files[0] && send(file, () => file.files[0]).then(() => { file.value = ""; });
  const sample = el("button", {}, t("sample_page"));
  sample.onclick = () => send(sample, async () => (await fetch("/sample.jpg")).blob());

  const next = student.next
    ? el("div", { className: "card" },
        el("strong", {}, topic(student.next.id)),
        el("div", { className: "muted" }, t(student.next.reason, { topic: student.next.weak && topic(student.next.weak) })),
        el("ol", { className: "practice" }, ...student.next.practice.map((q) => el("li", {}, q, " ", spoken(q) && speaker(spoken(q))))))
    : el("p", {}, t("all_learnt"));
  const waitingRows = waiting.map((photo) => el("li", { className: "card row" },
    t(photo.refused ? "refused" : "waiting"),
    photo.refused ? el("button", { onclick: async () => { await removePhoto(photo.id); reopen(); } }, t("remove")) : null));
  open(student.name, classScreen, t("help_student"), upload, isDemo ? el("p", {}, sample) : null,
    el("h2", {}, t("practise_next")), next,
    student.pages.length + waiting.length ? el("h2", {}, t("homework")) : null,
    el("ul", { className: "list" }, ...waitingRows, ...student.pages.map((page) =>
      el("li", {}, el("button", { onclick: () => go(pageScreen, page.id, id), disabled: page.status === "checked" },
        t("page_n", { n: page.id }), el("span", { className: "muted" }, t(page.status)))))),
    el("h2", {}, t("topics")),
    el("ul", { className: "list" }, ...student.topics.map((item) =>
      el("li", { className: "card" }, topic(item.id), el("div", { className: "muted" }, t(item.state)),
        item.score && el("div", {}, t("score", { before: item.score[0], after: item.score[1], size: item.score[2] }))))));
}

function answerRow(item) {
  const row = el("li", { className: "card answer" });
  const verdict = el("p", { className: "verdict", ariaLive: "polite" });
  const question = el("input", { value: item.question });
  const answer = el("input", { value: item.answer });
  const ticks = el("div", { className: "ticks" });
  const state = { correct: item.correct, automatic: item.automatic ?? item.correct !== null, expected: item.expected };

  function draw() {
    row.classList.toggle("right", state.correct === true);
    row.classList.toggle("wrong", state.correct === false);
    verdict.textContent = state.correct === null ? t("mark_this")
      : state.correct ? `✓ ${t("right")}` : `✗ ${state.automatic ? t("wrong_should", { answer: state.expected }) : t("wrong")}`;
    ticks.hidden = state.automatic;
    ticks.replaceChildren(...[[true, `✓ ${t("right")}`], [false, `✗ ${t("wrong")}`]].map(([value, label]) =>
      el("button", { type: "button", ariaPressed: String(state.correct === value),
        onclick: () => { state.correct = state.correct === value ? null : value; draw(); } }, label)));
  }

  let latest = 0;
  async function markAgain() {
    const mine = ++latest;
    Object.assign(state, { correct: null, automatic: false, expected: null });
    draw();
    const result = await api("/mark", { json: { question: question.value, answer: answer.value } });
    if (mine !== latest) return;
    if (result.correct !== null) Object.assign(state, { correct: result.correct, automatic: true, expected: result.expected });
    draw();
  }
  question.onchange = answer.onchange = () => markAgain().catch(() => warn(t("no_load")));

  const remove = el("button", { type: "button", onclick: () => row.remove() }, t("remove"));
  question.ariaLabel = t("question");
  answer.ariaLabel = t("child_wrote");
  row.append(el("div", { className: "field" }, t("question"), withMic(question, "maths")),
    el("div", { className: "field" }, t("child_wrote"), withMic(answer, "maths")), verdict, ticks, remove);
  row.read = () => ({ question: question.value, answer: answer.value, ...state });
  draw();
  return row;
}

async function pageScreen(current, id, studentId) {
  const page = await api(`/pages/${id}`);
  if (!current()) return;
  const toStudent = (isCurrent) => studentScreen(isCurrent, studentId);

  if (page.status === "reading") {
    open(page.student, toStudent, t("reading_page"), el("p", {}, t("reading_page")));
    setTimeout(() => current() && go(pageScreen, id, studentId), 3000);
    return;
  }

  const image = el("img", { src: `/api/pages/${id}/photo`, alt: t("photo") });
  const frame = el("div", { className: "photo" }, image);
  image.onclick = () => frame.classList.toggle("big");
  const rows = el("ul", { className: "list" }, ...(draft ?? page.answers).map(answerRow));
  draft = null;
  const add = el("button", { type: "button", onclick: () => rows.append(answerRow({ question: "", answer: "", correct: null })) }, `+ ${t("add_missed")}`);
  const save = el("button", { className: "main" }, t("save"));
  save.onclick = () => during(save, t("no_save"), async () => {
    const answers = [...rows.children].map((row) => row.read()).filter((a) => a.question.trim());
    const unmarked = answers.filter((a) => a.correct === null).length;
    if (unmarked) {
      warn(t("still_to_mark", { n: unmarked }));
      rows.querySelector("li:not(.right):not(.wrong)")?.scrollIntoView();
      return;
    }
    await api(`/pages/${id}/confirm`, { json: { answers } });
    if (current()) go(studentScreen, studentId);
  });
  const retry = el("button", {}, t("read_again"));
  retry.onclick = () => during(retry, t("no_load"), async () => {
    await api(`/pages/${id}/retry`, { method: "POST" });
    go(pageScreen, id, studentId);
  });

  const advice = t(page.status === "failed" ? "failed_help" : "compare");
  open(page.student, toStudent, advice, el("div", { className: "check" }, frame,
    el("div", {}, el("p", {}, advice), page.status === "failed" ? retry : null, rows, el("p", {}, add), save)));
}

async function sendWaiting() {
  if (!(await waitingPhotos()).some((photo) => !photo.refused)) return;
  const before = screen;
  const sent = await sendPhotos();
  // Refresh a child's page so the photo moves from waiting to reading. Never disturb an answer check.
  if (Object.keys(sent).length && before === screen && !main.querySelector(".check")) reopen();
}
const sendQuietly = () => sendWaiting().catch((error) => console.error(error));

picker.append(...Object.entries(LANGUAGES).map(([code, name]) => el("option", { value: code }, name)));
picker.value = language;
picker.onchange = () => {
  draft = main.querySelector(".check") && [...main.querySelectorAll(".answer")].map((row) => row.read());
  setLanguage(picker.value);
  reopen();
};
setLanguage(language);

window.addEventListener("online", sendQuietly);
document.addEventListener("visibilitychange", () => { if (!document.hidden) sendQuietly(); });
navigator.serviceWorker?.register("/sw.js").catch((error) => console.error(error));
go(start);
