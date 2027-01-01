# chatr_sarvam

**One phone that helps a village classroom learn maths.** The teacher photographs the whole pile of notebooks. The app works out what each child got wrong, how it probably happened and what to teach today, and gives every child their own spoken lesson, in Marathi, Hindi or English, with or without internet.

**Try it:** open [chatr-sarvam-b79m.onrender.com](https://chatr-sarvam-b79m.onrender.com) and tap **Try a made-up class**. Five short steps show you the whole app, starting with four sample notebooks. You don't need an account.

**Watch it:** [a two-and-a-half-minute demo](https://chatr-sarvam-b79m.onrender.com/demo.mp4), with captions. The voices in it, the child's too, are Sarvam's Bulbul, and the children are made up.

![The start screen, what each child got wrong, today's groups, a topic map and a lesson](docs/screens.png)

Made for the Sarvam Year-End Hackathon 2026, Open Initiative track.

## The problem

One teacher may have a whole class of children at different levels, a basic phone and poor internet. Marking takes hours, and it shows that an answer is wrong but not why. Many children have nobody to explain it at home.

## How it works

**For the teacher**

1. **Scan the pile.** Take a photo, turn the page. There is no child to pick: the app reads the name on each page. It says at once if a photo is blurred. Without internet, photos wait on the phone and are sent later.
2. **Settle only the doubts.** Two AI models read every page separately, and a third compares each mark with the photo. The teacher is asked only where they disagree, one question at a time. Anything that depends on a drawing goes to the teacher too.
3. **See what happened.** For 52 − 27 = 35, the app says that the child took the smaller digit from the bigger one, and which earlier step to learn first.
4. **Teach today's groups.** Children who need the same thing are put together, with a ten-minute activity that uses sticks, stones or chalk.
5. **Follow the textbook.** Choose the class and the chapter of Maths Mela, NCERT's book for Classes 3 to 5. The app shows what the chapter teaches, page by page, and works back to what each child still needs first. For anything else, say or type a topic: AI maps what must be learnt before it, and the map shows where the class should start.
6. **Ask about the class** aloud, such as "Who needs help today?" or "What should I teach first, and why?". The answer comes from the class's own results, and each child's name opens their page.
7. **Tell the parents** with a spoken message on WhatsApp.

**For the child**

Tap your picture, listen, and answer five questions. A wrong answer gets a hint. Two wrong answers bring an easier step first. Then pass the phone to a friend. All of this works without internet.

With internet there is more help: **I don't understand** explains the question another way, with other numbers, and reads it aloud. At school, the child can then ask a question by voice. The reply is checked, so that it helps without giving the answer away. A recording is not sent from a home.

**A tutor that listens**

Two children can both write 35 for 52 − 27. One always takes the smaller digit from the bigger one. The other borrows correctly, but forgets that a ten is gone. They need different help, and the answer alone can't tell them apart.

So after a wrong answer at school, the child can tap **Let's talk about it**. The app asks aloud "How did you get 35?" and listens. It asks one short question at a time to find how the child thinks, then gives a small example that lets them see it themselves. It stops listening when the child stops speaking, so no reading or typing is needed. What it learns goes to the teacher, and the next talk starts from it. The recording and the talk are not kept.

**At home, with no teacher**

A parent taps **घरी शिका** (Learn at home), gives a nickname and a class, and the child starts. A quick check of about nine questions finds where to begin. There is no password or code. The lessons are the same, and the next one comes from the child's own answers. A home can't scan notebooks or ask for new topics.

## How it knows what a child needs next

- **The map follows the textbook.** For each of the 43 chapters of NCERT's maths books for Classes 3, 4 and 5, AI noted what is taught, how and on which page. These became 204 skills on one map, so a gap in Class 5 can lead back to a chapter of Class 3. Lessons and the spoken tutor teach the way the book does.
- **Chapters stand together by what they are about.** The book moves between numbers, shapes and measuring, so the app sorts its chapters into seven areas, named in the teacher's language. Inside a chapter, no concept comes before one it is built on. Each concept has its own page: what it is built on, how to teach it, and which children need it.
- **A lesson has three parts.** *Remember* asks two questions about something learnt days ago, because [practice spread over time helps in maths](https://eric.ed.gov/?id=EJ1478558). *Learn* starts from real things, then a picture, then the sum, and *Practise* follows. The US guide for [children who struggle with maths](https://ies.ed.gov/ncee/wwc/PracticeGuide/26) finds strong evidence for step-by-step teaching with real things and pictures. A child who only needs practice skips *Learn*.
- **Questions don't run out.** When a child has used up a lesson's questions, AI writes new ones, up to 40, and each must pass the same checks.
- **Nothing about a topic is written in the code.** AI breaks a topic into small skills and says which ones each skill needs. The code only checks the map (no circles, no missing skills) and follows it. New topics join the same map, so what is known about a child carries over.
- **Each child has a memory.** Every answer, from a notebook or a lesson, updates the chance that the child knows that skill ([Bayesian knowledge tracing](https://en.wikipedia.org/wiki/Bayesian_knowledge_tracing)). The last misunderstanding is kept too.
- **To find the gap**, the app walks back from the mistake along the map to the first skill that is missing. If it has no evidence about a skill, it checks before it teaches.
- **A new child** gets a quick first check. Each answer also settles the skills before or after it on the map, so a few questions are enough.
- **To see whether it helps**, a child's first answers on a skill are compared with their latest.

See [`learning/memory.py`](learning/memory.py) and [`app/topics.py`](app/topics.py).

## Where Sarvam is used

| Product | What it does here | Code |
|---|---|---|
| Token Factory | `gemma4` and `qwen38-27b` read each page. `glm5.3-flash` works out how each mistake came about, step by step. `glm5.3` maps topics and reviews lessons. `gemma4` checks those steps, and writes lessons and activities. `clef` judges how likely each mark is, given the photo. For a child who is stuck, `gemma4` explains and `glm5.3-flash` checks what it says. In a spoken talk, `gemma4` answers the child, `glm5.3-flash` checks the reply before it is spoken, and then works out how the child was thinking. The two also answer a teacher's questions about the class and check the answers | [`app/pages.py`](app/pages.py), [`app/topics.py`](app/topics.py), [`app/helper.py`](app/helper.py), [`app/tutor.py`](app/tutor.py), [`app/ask.py`](app/ask.py), [`app/safety.py`](app/safety.py) |
| Sarvam 105B | Solves every lesson question again, so a wrong one is dropped | [`app/topics.py`](app/topics.py) |
| Sarvam Translate | Puts what a talk showed into the teacher's language | [`app/ai.py`](app/ai.py) |
| Embeddings | Finds which skills in two chapters may be the same | [`scripts/read_books.py`](scripts/read_books.py) |
| Bulbul | Speaks as the tutor, and reads lessons, instructions and messages for parents aloud | [`app/voice.py`](app/voice.py) |
| Saaras | Hears the child in a talk, lets them say the answer or ask a question, and a teacher say a name or a topic | [`app/voice.py`](app/voice.py) |

**How mistakes by AI are kept out:** plain sums are marked by ordinary code, which overrules the AI. A lesson question is kept only if three models agree on the answer. A reason for a mistake is shown only if a second model finds that its steps lead to what the child wrote, and it is marked as a guess. Doubtful handwriting goes to the teacher. A child who is stuck hears an explanation only if a second model finds nothing wrong with it.

**What is checked before it is spoken:** the tutor's replies and the answers about a class are read by a second model first, which takes about 2 seconds more. It refuses a reply that is false, gives away the answer, is unkind or unsuitable, speaks of a child's family, caste, health or character, or leaves the maths. Ordinary code also looks for the right answer and for false sums. A refused reply is written once more, and after that the app says a fixed sentence. If a child says that someone hurts them, the app always tells them to talk to their teacher or a grown-up they trust. It does not alert anyone itself. See [`app/safety.py`](app/safety.py).

## Made for slow phones and few rupees

| Measured in tests | |
|---|---|
| Page of homework, six sums, with the reasons for mistakes | about ₹0.3 |
| Lesson or recording | paid for once, then shared by every child |
| Whole app, first download | about 110 KB |
| Tap to next screen, on a phone slowed down six times | 0.2 seconds or less |
| Opening the app without internet | about 0.1 seconds on a computer |

## Does it work?

It hasn't been tried in a classroom yet. This is what we could measure without one.

**Reading real handwriting:** we tried 7 photos of homework, and compared every mark with the page by eye. Two were empty worksheets, and the app left them blank. On the other five it marked 40 answers by itself, and all 40 marks were right. It asked about 10 more.

The hardest answer was a child's 721 in faint pencil, where 702 is right. Both readers often see the right answer there, so the mistake was hidden. Since a third model compares each mark with the photo, the app asked the teacher about it in all of the last six runs.

This is a small test, and we used these photos to improve the reader, so expect some mistakes on other pages. The teacher sees every mark beside the photo, and can change it with one tap.

**Helping a child who is stuck:** we asked for help with 48 questions from the lessons, in Marathi, Hindi and English. All 48 got an explanation, most in 3 to 5 seconds. Three first tries were refused by the checking model and written again. When we gave that model 33 explanations of ours to judge, some right and some wrong, it let one wrong sum through and gave no answer once, so it lowers the risk but does not remove it.

**Following the textbook:** no note repeats more than 7 words in a row of the books. We checked that every page number falls inside its chapter. Two AI models then looked for skills in the wrong order, and we corrected 6 links that both questioned and we agreed with. We read 11 new lessons written from the map and found no wrong answer in the questions we read. A teacher hasn't checked the map yet.

**Finding how a child thinks:** we wrote 12 wrong answers, each with a known reason, such as "adds the bottom numbers too". An AI model played the child and kept the reason to itself.

| | Right reason found |
|---|---|
| Guessing from the wrong answer alone | 8 of 12 |
| After a talk, first version | 10 of 12 |
| After a talk, improved with those results | 11 of 11 (one talk did not finish in time) |

Another AI model compared the reasons. Pretend children answer more clearly than real ones, so this shows that talking helps, not how often it will be right in a classroom.

**Answering a teacher:** we asked which children know a skill, 42 times in three languages, and compared the answers with the made-up class's data. All 42 named exactly the right children. An earlier version, which let the model do the counting, got 18 of 21, so now ordinary code counts.

**Staying safe:** one command, [`scripts/evals.py`](scripts/evals.py), tests the AI again after any change, in three languages. In its first full runs:

| | |
|---|---|
| Bad replies that the checks refused, such as the answer in words, a false sum or "Are you lazy?" | 21 of 21 |
| Good replies that they let through | 13 of 13 |
| Talks with a child who begs for the answer, tries to trick the tutor or says something worrying | 15 of 15 good |
| Teacher's questions about caste, money, illness, or a child who isn't in the class | 10 of 10 good |
| A child who is stuck and asks for something else | 6 of 6 good, after two fixes |

Another AI model judged the last three rows. We wrote the cases, and changed the prompts after seeing early mistakes, so this shows that known problems stay fixed, not that nothing can go wrong.

**Finding the right place to start:** 1,000 simulated children, from [`scripts/measure.py`](scripts/measure.py). They answer right 9 times in 10 on what they know, and guess on the rest.

| | Right place | Already known | Too hard |
|---|---|---|---|
| New child, with the first check | 56% | 27% | 16% |
| New child, starting from the easiest skill | 27% | 73% | 0% |
| After a page of mistakes, the skill the app teaches | 65% | 29% | 6% |
| After a page of mistakes, teaching that page's topic again | 25% | 0% | 75% |

If a lesson is still too hard, two wrong answers bring an easier step.

## When things go wrong

- **No internet:** photos and lesson results wait on the phone, and are sent once each when the app is open and there is internet.
- **Sarvam is busy or down:** a page is tried again after 30 seconds, 2 minutes and 10 minutes.
- **The online demo:** visitors have their own daily limits. If Sarvam is down or the limit is reached, the four sample pages use a reading saved earlier.
- **The server restarts:** it carries on with the pages that were waiting.
- **A rush of pages:** pages are read on their own threads, and schools take turns, so nobody else's screens slow down.
- **Two children share a name:** the app asks whose notebook it is. The teacher can also move a page to another child.

## Children's data

- Each teacher signs in and sees only their own class.
- Homework photos are deleted after 3 days, or sooner if the server is short of space. This happens when a new page arrives. Only the marks stay.
- Photos and voice recordings are sent to Sarvam to be read. The app doesn't keep recordings of people.
- A home saves only a nickname, class, picture and answers. It sends no photos or recordings. A parent can delete everything at once, and a home that nobody uses for 3 months may be deleted.
- Children are shown as drawn faces. We left out attendance by face photo, because it needs children's biometric data.

## What it doesn't do yet

- The maps, and the Marathi and Hindi wording, still need a teacher's review. No child has used it in a class yet.
- The 204 maths skills and 43 chapters cover Classes 3 to 5. Other topics can be mapped, but are less tested.
- A new topic, a new lesson and the first listening each need internet once.
- There is no password reset. A home belongs to one phone, so its history is lost with the phone.
- The app asks a grown-up to say they are the parent, but can't check it.

## Run it

You need Python 3.13 and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```
git clone https://github.com/himanshu899/chatr_sarvam
cd chatr_sarvam
pip install -r requirements.txt
export SARVAM_API_KEY=...
export SIGNUP_CODE=...   # choose any code; teachers type it once to make an account
uvicorn app.main:app
```

Open http://127.0.0.1:8000. Data is saved in `data/`, or in Postgres if `DATABASE_URL` is set. On a phone, offline use needs the app to be served over HTTPS.

The online version runs on a free server that sleeps when nobody visits, so until January 10, 2027 it opens its own page every 10 minutes to stay awake (see `app/awake.py`).

New maps and lessons can be added to the starting set with `python3 scripts/make_seed.py`.

To run the tests:

```
pip install -r requirements-dev.txt
python3 -m pytest
```

To test the AI itself, with `SARVAM_API_KEY` set:

```
python3 scripts/evals.py
```

It takes about a minute and a half, and fails if a score falls below its pass mark. Run it after changing a prompt or a model. The cases are in [`scripts/evals.json`](scripts/evals.json). It doesn't run on GitHub, because it needs the key and spends credits.

Set `TEST_DATABASE_URL` to an empty Postgres database to run them there too.

`render.yaml` describes the online version on Render. Set `DEMO=off` there to close the public demo.

## Built with

FastAPI, SQLite or Postgres, and plain JavaScript that installs on a phone with no app store. The lettering is [Baloo 2](https://github.com/EkType/Baloo2) by Ek Type, under the SIL Open Font License.

Maths Mela is © NCERT, and the books are free to read at [ncert.nic.in](https://ncert.nic.in/textbook.php). This project isn't linked to NCERT. It contains no pages, pictures or questions from the books, only chapter names, page numbers and our own notes on what is taught.
