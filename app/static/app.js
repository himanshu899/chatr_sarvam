const main = document.getElementById("main");
const notice = document.getElementById("notice");
const back = document.getElementById("back");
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
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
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
    warn(message);
  } finally {
    button.disabled = false;
  }
}

function open(title, goBack, ...content) {
  document.getElementById("title").textContent = title;
  back.hidden = !goBack;
  back.onclick = goBack && (() => go(goBack));
  main.replaceChildren(...content);
  window.scrollTo(0, 0);
}

async function go(show, ...args) {
  const mine = ++screen;
  warn("");
  try {
    await show(() => mine === screen, ...args);
  } catch (error) {
    console.error(error);
    if (mine === screen) warn("Could not load this. Check the connection and try again.");
  }
}

async function classScreen(current) {
  const students = await api("/students");
  if (!current()) return;
  const name = el("input", { placeholder: "Child's name", required: true, maxLength: 60, ariaLabel: "Child's name" });
  const level = el("select", { ariaLabel: "Class" }, ...[3, 4, 5].map((n) => el("option", { value: n }, `Class ${n}`)));
  const add = el("button", { className: "main" }, "Add child");
  const form = el("form", {}, name, level, add);
  form.onsubmit = (event) => {
    event.preventDefault();
    during(add, "Could not add the child. Try again.", async () => {
      await api("/students", { json: { name: name.value, class_level: Number(level.value) } });
      go(classScreen);
    });
  };
  const list = el("ul", { className: "list" }, ...students.map((student) =>
    el("li", {}, el("button", { onclick: () => go(studentScreen, student.id) },
      student.name, el("span", { className: "muted" }, `Class ${student.class_level}`)))));
  open("My class", null,
    students.length ? list : el("p", { className: "muted" }, "Add the first child to begin."),
    el("h2", {}, "Add a child"), form);
}

// A phone photo can be 5 MB. This keeps writing readable at a fraction of the data.
async function shrink(file) {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, 2000 / Math.max(image.width, image.height));
  const canvas = el("canvas", { width: Math.round(image.width * scale), height: Math.round(image.height * scale) });
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((done, fail) =>
    canvas.toBlob((blob) => (blob ? done(blob) : fail(new Error("Could not read the photo"))), "image/jpeg", 0.85));
}

const PAGE_STATE = { reading: "Reading…", ready: "Check answers", failed: "Could not read", checked: "Done" };
const TOPIC_STATE = { learnt: "Learnt", weak: "Needs practice", unknown: "Not enough answers yet" };

async function studentScreen(current, id) {
  const student = await api(`/students/${id}`);
  if (!current()) return;

  const file = el("input", { type: "file", accept: "image/*", className: "file" });
  const upload = el("label", { className: "button main" }, "📷 Add homework photo", file);
  file.onchange = () => {
    if (!file.files[0]) return;
    during(file, "The photo was not sent. Check the connection and try again.", async () => {
      const photo = await shrink(file.files[0]);
      const page = await api(`/students/${id}/pages`, { method: "POST", body: photo });
      if (current()) go(pageScreen, page.id, id);
    }).then(() => { file.value = ""; });
  };

  const next = student.next
    ? el("div", { className: "card" },
        el("strong", {}, student.next.name), el("div", { className: "muted" }, student.next.reason),
        el("ol", { className: "practice" }, ...student.next.practice.map((q) => el("li", {}, q))))
    : el("p", {}, "Every topic for this class is learnt.");
  open(student.name, classScreen, upload,
    el("h2", {}, "Practise next"), next,
    student.pages.length ? el("h2", {}, "Homework") : null,
    el("ul", { className: "list" }, ...student.pages.map((page) =>
      el("li", {}, el("button", { onclick: () => go(pageScreen, page.id, id), disabled: page.status === "checked" },
        `Page ${page.id}`, el("span", { className: "muted" }, PAGE_STATE[page.status]))))),
    el("h2", {}, "Topics"),
    el("ul", { className: "list" }, ...student.topics.map((topic) =>
      el("li", { className: "card" }, topic.name, el("div", { className: "muted" }, TOPIC_STATE[topic.state])))));
}

function answerRow(item) {
  const row = el("li", { className: "card answer" });
  const verdict = el("p", { className: "verdict", ariaLive: "polite" });
  const question = el("input", { value: item.question });
  const answer = el("input", { value: item.answer });
  const ticks = el("div", { className: "ticks" });
  const state = { correct: item.correct, automatic: item.correct !== null, expected: item.expected };

  function draw() {
    row.classList.toggle("right", state.correct === true);
    row.classList.toggle("wrong", state.correct === false);
    verdict.textContent = state.correct === null ? "Please mark this one"
      : state.correct ? "✓ Right" : state.automatic ? `✗ Wrong, should be ${state.expected}` : "✗ Wrong";
    ticks.hidden = state.automatic;
    ticks.replaceChildren(...[[true, "✓ Right"], [false, "✗ Wrong"]].map(([value, label]) =>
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
  question.onchange = answer.onchange = () => markAgain().catch(() => warn("Could not mark that answer. Check the connection."));

  const remove = el("button", { type: "button", onclick: () => row.remove() }, "Remove");
  row.append(el("label", {}, "Question", question), el("label", {}, "Child wrote", answer), verdict, ticks, remove);
  row.read = () => ({ question: question.value, answer: answer.value, correct: state.correct });
  draw();
  return row;
}

async function pageScreen(current, id, studentId) {
  const page = await api(`/pages/${id}`);
  if (!current()) return;
  const toStudent = (isCurrent) => studentScreen(isCurrent, studentId);

  if (page.status === "reading") {
    open(page.student, toStudent, el("p", {}, "Reading the page. This takes about 10 seconds. You can go back and add more photos."));
    setTimeout(() => current() && go(pageScreen, id, studentId), 3000);
    return;
  }

  const image = el("img", { src: `/api/pages/${id}/photo`, alt: "Homework photo" });
  const frame = el("div", { className: "photo" }, image);
  image.onclick = () => frame.classList.toggle("big");
  const rows = el("ul", { className: "list" }, ...page.answers.map(answerRow));
  const add = el("button", { type: "button", onclick: () => rows.append(answerRow({ question: "", answer: "", correct: null })) }, "+ Add a missed question");
  const save = el("button", { className: "main" }, "Everything matches the photo. Save");
  save.onclick = () => during(save, "Not saved. Check the connection and try again.", async () => {
    const answers = [...rows.children].map((row) => row.read()).filter((a) => a.question.trim());
    const unmarked = answers.filter((a) => a.correct === null).length;
    if (unmarked) {
      warn(`${unmarked} still to mark. Tap ✓ or ✗, or remove them.`);
      rows.querySelector("li:not(.right):not(.wrong)")?.scrollIntoView();
      return;
    }
    await api(`/pages/${id}/confirm`, { json: { answers } });
    if (current()) go(studentScreen, studentId);
  });
  const retry = el("button", {}, "Read the photo again");
  retry.onclick = () => during(retry, "Could not try again.", async () => {
    await api(`/pages/${id}/retry`, { method: "POST" });
    go(pageScreen, id, studentId);
  });

  const advice = page.status === "failed"
    ? "The photo could not be read. Try again, or type the answers yourself."
    : "Compare each answer with the photo. The reader sometimes corrects a child's mistake. Tap the photo to zoom.";
  open(page.student, toStudent, el("div", { className: "check" }, frame,
    el("div", {}, el("p", {}, advice), page.status === "failed" ? retry : null, rows, el("p", {}, add), save)));
}

go(classScreen);
