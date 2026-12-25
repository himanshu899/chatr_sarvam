// The child's side: tap a face, do a five-minute lesson, hand the phone on. It works without internet.
import { art, button, childOf, easier, el, go, header, lessonPath, nameOf, notice, read, readIfPossible, saved, saveResult, state } from "./core.js";
import { newId } from "./db.js";
import { face, icon, picture, star } from "./draw.js";
import { canListen, listen, stopListening, voiceUrl } from "./sound.js";
import { spoken, t } from "./text.js";

function pick(skill, kind) {
  const members = state.school.groups.find((g) => g.skill === skill && g.kind === kind)?.students;
  const students = members ? members.map(childOf) : state.school.students;
  return { parts: [header(t("pick_face"), { back: "who", look: "learn", lines: () => [t("pick_face")] }), el("main", {},
    students.length ? el("div", { className: "pick" }, students.map((s) => el("button", { type: "button", onclick: () => go(`lesson/${s.id}`) }, art(face(s.look)), s.name)))
      : el("p", {}, t("no_children")))] };
}

const LENGTH = 5; // questions in one lesson, about five minutes
// A different handful each time, still from easy to hard.
const handful = (questions) => questions.map((question, item) => ({ ...question, item, luck: Math.random() }))
  .sort((a, b) => a.luck - b.luck).slice(0, LENGTH).sort((a, b) => a.item - b.item);

const plain = (text) => text.toLowerCase().replace(/[\s.,।]/g, "");

function lesson(id) {
  const student = childOf(id);
  if (!student) return pick();
  const main = el("main", {});
  const title = el("h1", {}, "");
  const progress = el("i", {});
  let lines = [], open = true;
  let missed = 0, droppedTo = false; // one easier step in a lesson is enough

  const show = (say, ...parts) => {
    main.replaceChildren(el("div", { className: "progress" }, progress), ...parts.filter(Boolean));
    main.scrollTo(0, 0);
    lines = say;
    if (say.length) readIfPossible(...say);
  };
  const next = (label, action) => button("go", label, action, "play");

  const start = async (skill, kind) => {
    title.textContent = nameOf(skill);
    show([], el("p", { className: "end" }, t("preparing")));
    let plan;
    try {
      plan = await saved(lessonPath(skill));
    } catch (error) {
      console.error(error);
      if (open) show([], el("div", { className: "end" }, el("p", {}, t("no_lesson")), next(t("try_again"), () => start(skill, kind)), button("plain", t("pass_phone"), () => go("pick"))));
      return;
    }
    if (!open) return;
    missed = 0;
    const slides = kind === "teach" ? plan.explain : [];
    const questions = handful(plan.questions);
    const steps = slides.length + questions.length;
    const answers = [];
    const done = (n) => { progress.style.width = `${100 * n / steps}%`; };

    const explain = (n) => {
      if (n === slides.length) return question(0);
      const slide = slides[n];
      done(n);
      show([slide.say], el("h2", {}, t("five_minutes")), art(picture(slide.picture)), el("p", { className: "sum big" }, slide.show), el("p", {}, slide.say),
        next(t("next"), () => explain(n + 1)), button("plain", t("hear"), () => read(...lines), "say"));
      fetchVoice(slides[n + 1]?.say ?? questions[0].q);
    };

    const finish = () => {
      done(steps);
      const right = answers.filter((a) => a.correct).length;
      const all = answers.length;
      if (right === all && student.next?.skill === skill) {
        student.next = student.then ? { ...student.next, skill: student.then, kind: "teach", state: "new", slip: "" } : null;
        student.then = null;
      } else if (student.next?.skill === skill) student.next = { ...student.next, kind: "teach" };
      saveResult({ id: newId(), student_id: student.id, skill, answers }).catch((error) => { console.error(error); notice(t("no_net")); });
      const words = t(right >= all - 1 ? "good" : "kept_trying");
      return { right, all, words };
    };

    const question = (n) => {
      if (n === questions.length) {
        const { right, all, words } = finish();
        show([words], el("div", { className: "end" }, art(star), el("h2", {}, words), el("p", {}, t("n_right", { n: right, all })),
          student.next ? next(t("another"), () => start(student.next.skill, student.next.kind)) : el("p", {}, t("all_known")),
          button("plain", t("pass_phone"), () => go("pick"))));
        return;
      }
      const item = questions[n];
      done(slides.length + n);
      let tries = 0;
      const help = el("div", { "aria-live": "polite", style: "display: grid; gap: 12px" });
      const options = item.options.map((option, place) => el("button", { type: "button", className: "answer", onclick: () => choose(place) }, option));
      const choose = (place) => {
        const control = options[place], correct = place === item.answer;
        if (control.disabled) return;
        if (++tries === 1) {
          answers.push({ item: item.item, correct });
          if (!correct) missed++;
        }
        control.disabled = true;
        control.classList.add(correct ? "yes" : "no");
        if (!correct && tries === 1) {
          help.replaceChildren(el("p", { className: "card sunny" }, `${t("try_again")} ${item.hint}`));
          readIfPossible(t("try_again"), item.hint);
          return;
        }
        options.forEach((o) => { o.disabled = true; });
        options[item.answer].classList.add("yes");
        const words = correct ? t("good") : t("answer_is", { answer: item.options[item.answer] });
        const lower = missed >= 2 && !droppedTo && easier(student, skill);
        help.replaceChildren(el("p", { className: "card" }, words), lower ? next(t("easier"), () => {
          droppedTo = true;
          finish();
          start(lower, "teach");
        }) : next(t("next"), () => question(n + 1)));
        help.scrollIntoView({ block: "end" });
        readIfPossible(words, lower && t("easier"));
      };
      show([item.q], el("h2", {}, t("show_know")), art(picture(item.picture)), el("p", { className: "sum" }, item.q), el("div", { className: "two" }, options), help,
        el("div", { className: "two" }, button("plain", t("hear"), () => read(item.q), "say"), speakAnswer(item.options, choose)));
      if (questions[n + 1]) fetchVoice(questions[n + 1].q);
    };
    explain(0);
  };

  if (student.next) start(student.next.skill, student.next.kind);
  else show([t("all_known")], el("div", { className: "end" }, art(star), el("h2", {}, t("all_known")), button("plain", t("pass_phone"), () => go("pick"))));
  const top = header("", { back: "pick", look: "learn", lines: () => lines });
  top.querySelector("h1").replaceWith(title);
  return { update: null, leave: () => { open = false; }, parts: [top, main] };
}

// Gets the next line ready while this one is being read, so it plays at once. The service worker keeps it.
const fetchVoice = (line) => { if (!state.offline) fetch(voiceUrl(spoken(line))).catch(() => {}); };

function speakAnswer(options, choose) {
  if (!canListen || state.offline || state.school.teacher.home) return null; // a child's voice is never sent from a home
  const control = button("plain", t("say_answer"), async () => {
    if (stopListening) return stopListening(true);
    try {
      const text = await listen("maths", (now) => {
        control.classList.toggle("recording", now === "on");
        control.disabled = now === "busy";
        control.replaceChildren(art(icon(now === "on" ? "stop" : "mic")), t(now === "on" ? "stop" : "say_answer"));
      });
      const heard = text ? options.findIndex((option) => plain(option) === plain(text)) : -1;
      if (heard >= 0) choose(heard); else if (text !== null) notice(t("not_heard"));
    } catch (error) {
      notice(t(["NotAllowedError", "NotFoundError"].includes(error.name) ? "no_mic" : "no_net"));
    } finally {
      control.classList.remove("recording");
      control.disabled = false;
      control.replaceChildren(art(icon("mic")), t("say_answer"));
    }
  }, "mic");
  return control;
}

export const screens = { pick, lesson };
