// The child's side: tap a face, do a five-minute lesson, hand the phone on. It works without internet.
import { EACH, firstCheck, MOST } from "./check.js";
import { api, art, button, childOf, easier, el, go, header, isNew, lessonIfKept, lessonPath, nameOf, notice, read, readIfPossible, saved, savedLesson, saveResult, state, sync } from "./core.js";
import { newId } from "./db.js";
import { face, icon, picture, star } from "./draw.js";
import { canListen, listen, stopListening, voiceUrl } from "./sound.js";
import { language, spoken, t } from "./text.js";

function pick(skill, kind) {
  const members = state.school.groups.find((g) => g.skill === skill && g.kind === kind)?.students;
  const students = members ? members.map(childOf) : state.school.students;
  return { parts: [header(t("pick_face"), { back: "who", look: "learn", lines: () => [t("pick_face")] }), el("main", {},
    students.length ? el("div", { className: "pick" }, students.map((s) => el("button", { type: "button", onclick: () => go(`lesson/${s.id}`) }, art(face(s.look)), s.name)))
      : el("p", {}, t("no_children")))] };
}

const REMEMBER = 2; // questions at the start on something learnt days ago
const LENGTH = 5; // questions in one lesson, about five minutes
// A different handful each time, still from easy to hard.
const handful = (questions) => questions.map((question, item) => ({ ...question, item, luck: Math.random() }))
  .sort((a, b) => a.luck - b.luck).slice(0, LENGTH).sort((a, b) => a.item - b.item);

const plain = (text) => text.toLowerCase().replace(/[\s.,।]/g, "");

function lesson(id, chosen) {
  let student = childOf(id);
  if (!student) return pick();
  const main = el("main", {});
  const title = el("h1", {}, "");
  const progress = el("i", {});
  let lines = [], open = true;
  let missed = 0, droppedTo = false; // one easier step in a lesson is enough

  const show = (say, ...parts) => {
    main.replaceChildren(el("div", { className: "progress" }, progress), parted, ...parts.filter(Boolean));
    main.scrollTo(0, 0);
    lines = say;
    if (say.length) readIfPossible(...say);
  };
  const next = (label, action) => button("go", label, action, "play");

  // The parts of a lesson, so a child always knows where they are: remember, learn, practise.
  const parted = el("ol", { className: "parts", hidden: true });
  const part = (all, now) => {
    parted.hidden = all.length < 2;
    parted.replaceChildren(...all.map((name) => el("li", { ...(name === now ? { "aria-current": "step" } : {}) }, t(`part_${name}`))));
  };

  // Shows the child where today's step stands on their road, before it begins.
  const road = (skill, kind) => {
    let steps = student.path;
    if (!steps.some(([one, when]) => one === skill && when === "now")) { // a lesson the teacher chose
      const { skills } = state.school;
      const before = skills[skill].needs.filter((need) => student.states[need] === "known").at(-1);
      const after = Object.keys(skills).find((one) => skills[one].needs.includes(skill));
      steps = [[before, "known"], [skill, "now"], [after, "later"]].filter(([one]) => one);
    }
    title.textContent = student.name;
    progress.style.width = "0";
    const words = t("today_learn", { skill: nameOf(skill) });
    show([words], el("h2", {}, t("your_road")), el("div", { className: "card" }, steps.map(([one, when], n) => el("div", { className: "step" },
      el("span", { className: `dot ${when}` }, when === "known" ? "✓" : String(n + 1)), when === "now" ? el("h3", {}, nameOf(one)) : el("p", { className: "soft" }, nameOf(one))))),
      next(t("begin"), () => start(skill, kind)));
  };

  const start = async (skill, kind) => {
    title.textContent = nameOf(skill);
    show([], el("p", { className: "end" }, t("preparing")));
    let plan;
    try {
      plan = await savedLesson(skill);
    } catch (error) {
      console.error(error);
      if (open) show([], el("div", { className: "end" }, el("p", {}, t("no_lesson")), next(t("try_again"), () => start(skill, kind)), button("plain", t("pass_phone"), () => go("pick"))));
      return;
    }
    if (!open) return;
    missed = 0;
    const review = student.review && student.review !== skill ? student.review : null;
    const older = review && await lessonIfKept(review);
    if (!open) return;
    student.review = null; // once in a sitting
    const warm = older ? handful(older.questions).slice(0, REMEMBER) : [];
    const slides = kind === "teach" ? plan.explain : [];
    const questions = handful(plan.questions);
    const steps = warm.length + slides.length + questions.length;
    const parts = [warm.length && "remember", slides.length && "learn", "practise"].filter(Boolean);
    const answers = [];
    const result = { id: newId(), student_id: student.id, skill, answers };
    let sent = false;
    const send = () => saveResult(result).catch((error) => { console.error(error); notice(t("no_net")); });
    const done = (n) => { progress.style.width = `${100 * n / steps}%`; };

    const explain = (n) => {
      if (n === slides.length) return question(0);
      const slide = slides[n];
      done(warm.length + n);
      part(parts, "learn");
      show([slide.say], el("h2", {}, t("five_minutes")), art(picture(slide.picture)), el("p", { className: "sum big" }, slide.show), el("p", {}, slide.say),
        next(t("next"), () => explain(n + 1)), button("plain", t("hear"), () => read(...lines), "say"), stuckHelp(skill, `${slide.show}. ${slide.say}`));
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
      sent = true;
      send();
      const words = t(right >= all - 1 ? "good" : "kept_trying");
      return { right, all, words };
    };

    const remembered = [];
    const remember = (n) => {
      if (n < warm.length) return ask(warm[n], n, review, remembered, () => remember(n + 1));
      if (warm.length) {
        const old = { id: newId(), student_id: student.id, skill: review, answers: remembered };
        saveResult(old).catch((error) => { console.error(error); notice(t("no_net")); });
      }
      explain(0);
    };

    const question = (n) => {
      if (n === questions.length) {
        part([]);
        const { right, all, words } = finish();
        show([words], el("div", { className: "end" }, art(star), el("h2", {}, words), el("p", {}, t("n_right", { n: right, all })),
          student.next ? next(t("another"), () => start(student.next.skill, student.next.kind)) : el("p", {}, t("all_known")),
          button("plain", t("pass_phone"), () => go("pick"))));
        return;
      }
      ask(questions[n], warm.length + slides.length + n, skill, answers, () => question(n + 1));
      if (questions[n + 1]) fetchVoice(questions[n + 1].q);
    };

    // One question, about today's skill or the one being remembered.
    const ask = (item, at, about, kept, after) => {
      const today = about === skill;
      done(at);
      part(parts, today ? "practise" : "remember");
      let tries = 0;
      const help = el("div", { "aria-live": "polite", style: "display: grid; gap: 12px" });
      const options = item.options.map((option, place) => el("button", { type: "button", className: "answer", onclick: () => choose(place) }, option));
      const choose = (place) => {
        const control = options[place], correct = place === item.answer;
        if (control.disabled) return;
        if (++tries === 1) {
          kept.push({ item: item.item, correct });
          if (!correct && today) missed++;
        }
        control.disabled = true;
        control.classList.add(correct ? "yes" : "no");
        if (!correct && tries === 1) {
          help.replaceChildren(el("p", { className: "card sunny" }, `${t("try_again")} ${item.hint}`));
          readIfPossible(t("try_again"), item.hint);
          if (today && canTalk()) help.append(next(t("lets_talk"), () => talkOver(item, item.options[place], help)));
          return;
        }
        options.forEach((o) => { o.disabled = true; });
        options[item.answer].classList.add("yes");
        const words = correct ? t("good") : t("answer_is", { answer: item.options[item.answer] });
        const lower = today && missed >= 2 && !droppedTo && easier(student, skill);
        help.replaceChildren(el("p", { className: "card" }, words), lower ? next(t("easier"), () => {
          droppedTo = true;
          finish();
          start(lower, "teach");
        }) : next(t("next"), after));
        help.scrollIntoView({ block: "end" });
        readIfPossible(words, lower && t("easier"));
      };
      show([item.q], el("h2", {}, today ? t("show_know") : `${t("do_you_remember")} ${nameOf(about)}`), art(picture(item.picture)), el("p", { className: "sum" }, item.q), el("div", { className: "two" }, options), help,
        el("div", { className: "two" }, button("plain", t("hear"), () => read(item.q), "say"), speakAnswer(item.options, choose)), stuckHelp(about, `${item.q} (${item.options.join(" / ")})`));
    };
    // What the talk shows is kept with the answer. It can arrive after the lesson was sent, and then it is sent again.
    const talkOver = (item, chose, help) => {
      const about = { student_id: student.id, skill, shown: item.q, right: item.options[item.answer], chose };
      const answer = answers.at(-1);
      const talk = talkAbout(about, async (said) => {
        try {
          const { slip } = await api(`/talk/reason?${new URLSearchParams({ language })}`, { json: { ...about, talk: said } });
          answer.slip = slip;
          if (slip && sent) send();
        } catch (error) {
          console.error(error);
        }
      });
      help.replaceChildren(talk.place);
      talk.begin();
    };
    remember(0);
  };

  // A new child answers a few questions first, so nobody starts far below or above what they know.
  const check = async () => {
    title.textContent = t("check_title");
    show([], el("p", { className: "end" }, t("preparing")));
    const plan = firstCheck(state.school.skills, state.school.starting, student.class_level);
    let count = 0;
    const settle = (skill, answers) => {
      const passed = answers.length === EACH && answers.every((a) => a.correct);
      plan.answer(skill, passed);
      saveResult({ id: newId(), student_id: student.id, skill, answers, passed }).catch((error) => { console.error(error); notice(t("no_net")); });
      ask();
    };
    const finish = async () => {
      show([], el("p", { className: "end" }, "…"));
      student.checked = true;
      await Promise.race([sync(), new Promise((done) => { setTimeout(done, 6000); })]);
      const now = childOf(student.id) ?? student;
      if (!now.next || !Object.keys(now.states).length) { // without internet, the phone chooses until the server can
        const skill = plan.start();
        now.next = skill && { skill, kind: "teach", leads_to: skill, state: "weak", slip: "" };
        now.checked = true;
      }
      if (!open) return;
      student = now;
      const { next: first } = student;
      const words = first ? t("check_start", { skill: nameOf(first.skill) }) : t("all_known");
      progress.style.width = "100%";
      show([t("check_done"), words], el("div", { className: "end" }, art(star), el("h2", {}, t("check_done")), el("p", {}, words),
        first ? next(t("next"), () => start(first.skill, "teach")) : button("plain", t("pass_phone"), () => go("pick"))));
    };
    const ask = async () => {
      const skill = plan.next();
      if (!skill) return finish();
      let questions;
      try {
        questions = handful((await saved(lessonPath(skill))).questions).slice(0, EACH);
      } catch (error) { // without internet, an ordinary lesson may still be on the phone
        console.error(error);
        return start(student.next.skill, student.next.kind);
      }
      if (open) one(skill, questions, []);
    };
    const one = (skill, questions, answers) => {
      const item = questions[answers.length];
      progress.style.width = `${100 * count++ / (MOST * EACH)}%`;
      const choose = (correct) => {
        const all = [...answers, { item: item.item, correct }];
        if (correct && all.length < questions.length) one(skill, questions, all); else settle(skill, all);
      };
      show([count === 1 ? t("check_say") : "", item.q], count === 1 ? el("p", { className: "card sunny" }, t("check_say")) : null, el("h2", {}, t("check_ask")),
        art(picture(item.picture)), el("p", { className: "sum" }, item.q),
        el("div", { className: "two" }, item.options.map((option, place) => el("button", { type: "button", className: "answer", onclick: () => choose(place === item.answer) }, option))),
        el("div", { className: "two" }, button("plain", t("hear"), () => read(item.q), "say"), button("plain", t("dont_know"), () => choose(false))));
    };
    ask();
  };

  if (chosen) road(chosen, "teach");
  else if (student.next && isNew(student)) check();
  else if (student.next) road(student.next.skill, student.next.kind);
  else show([t("all_known")], el("div", { className: "end" }, art(star), el("h2", {}, t("all_known")), button("plain", t("pass_phone"), () => go("pick"))));
  const top = header("", { back: "pick", look: "learn", lines: () => lines });
  top.querySelector("h1").replaceWith(title);
  return { update: null, leave: () => { open = false; }, parts: [top, main] };
}

// Gets the next line ready while this one is being read, so it plays at once. The service worker keeps it.
const fetchVoice = (line) => { if (!state.offline) fetch(voiceUrl(spoken(line))).catch(() => {}); };

// A button that listens to the child and gives what was heard to got().
function listenButton(label, kind, got) {
  if (!canTalk()) return null;
  const control = button("plain", t(label), async () => {
    if (stopListening) return stopListening(true);
    try {
      const text = await listen(kind, (now) => {
        control.classList.toggle("recording", now === "on");
        control.disabled = now === "busy";
        control.replaceChildren(art(icon(now === "on" ? "stop" : "mic")), t(now === "on" ? "stop" : label));
      });
      if (text !== null) await got(text);
    } catch (error) {
      notice(t(["NotAllowedError", "NotFoundError"].includes(error.name) ? "no_mic" : "no_net"));
    } finally {
      control.classList.remove("recording");
      control.disabled = false;
      control.replaceChildren(art(icon("mic")), t(label));
    }
  }, "mic");
  return control;
}

// A spoken talk about a wrong answer, to find out how the child thinks. Gives everything that was said to ended(),
// also when the child stops early by choosing an answer or leaving.
function talkAbout(about, ended) {
  const place = el("div", { className: "talk", "aria-live": "polite" });
  const turn = el("button", { type: "button", className: "go" });
  const said = [];
  const here = () => place.isConnected;
  let over = false;
  const end = () => {
    if (over) return;
    over = true;
    watch.disconnect();
    turn.remove();
    if (said.length > 1) ended(said);
  };
  const watch = new MutationObserver(() => { if (!here()) { stopListening?.(false); end(); } });
  watch.observe(document.getElementById("app"), { childList: true, subtree: true });

  const label = (sign, key, working) => {
    turn.classList.toggle("recording", working === "on");
    turn.disabled = working === "busy";
    turn.replaceChildren(sign ? art(icon(sign)) : "", t(key));
  };
  const add = (who, text) => {
    said.push(text);
    turn.before(el("p", { className: `card ${who}` }, text));
    turn.scrollIntoView({ block: "end" });
  };
  const teach = async (text, last) => {
    add("sunny", text);
    if (last) end(); else label("mic", "speak");
    await readIfPossible(text);
    if (here() && !over && !stopListening && said.at(-1) === text) hear();
  };
  const hear = async () => {
    if (stopListening) return stopListening(true);
    try {
      const text = await listen("name", (now) => (now === "on" ? label("stop", "listening", "on") : label("", "thinking", "busy")), true);
      if (!here()) return;
      if (!text) { // null: another button took the microphone
        label("mic", "speak");
        return text === null ? undefined : notice(t("not_heard"));
      }
      add("child", text.slice(0, 400));
      await answer();
    } catch (error) {
      console.error(error);
      if (!here()) return;
      label("mic", "speak");
      notice(t(["NotAllowedError", "NotFoundError"].includes(error.name) ? "no_mic" : "no_net"));
    }
  };
  const answer = async () => {
    label("", "thinking", "busy");
    const { say, end: last } = await api(`/talk?${new URLSearchParams({ language })}`, { json: { ...about, talk: said } });
    if (here()) teach(say, last);
  };
  // After a lost connection the child's words are still there, so only the reply is asked for again.
  turn.onclick = () => (said.length % 2 ? hear() : answer().catch(() => { label("mic", "speak"); notice(t("no_net")); }));
  place.append(turn);
  return { place, begin: () => teach(t("how_got", { answer: about.chose })) };
}

const canTalk = () => canListen && !state.offline && !state.school.teacher.home; // a child's voice is never sent from a home

const speakAnswer = (options, choose) => listenButton("say_answer", "maths", (text) => {
  const heard = text ? options.findIndex((option) => plain(option) === plain(text)) : -1;
  if (heard >= 0) choose(heard); else notice(t("not_heard"));
});

// "I don't understand" explains it another way, and then the child can ask about it aloud.
function stuckHelp(skill, shown) {
  if (state.offline) return null;
  const place = el("div", { "aria-live": "polite", style: "display: grid; gap: 12px" });
  const explain = async (asked = "") => {
    const card = el("p", { className: "card sunny" }, "…");
    place.replaceChildren(...(asked ? [el("p", { className: "soft" }, `${t("you_asked")}: ${asked}`)] : []), card);
    card.scrollIntoView({ block: "nearest" });
    let say = t("no_help");
    try {
      ({ say } = await api(`/help?${new URLSearchParams({ language })}`, { json: { skill, shown: shown.slice(0, 400), asked: asked.slice(0, 200) } }));
    } catch (error) {
      console.error(error);
    }
    if (!card.isConnected) return; // the child has moved on
    card.textContent = say;
    place.append(...[el("div", { className: "two" }, button("plain", t("hear"), () => read(say), "say"),
      listenButton("ask_doubt", "name", (text) => (text ? explain(text) : notice(t("not_heard")))))]);
    place.scrollIntoView({ block: "end" });
    readIfPossible(say);
  };
  place.append(button("plain", t("stuck"), () => explain()));
  return place;
}

export const screens = { pick, lesson };
