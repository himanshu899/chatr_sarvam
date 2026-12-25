# chatr_sarvam

**One phone that helps a village classroom learn maths.** The teacher photographs the whole pile of notebooks. The app works out what each child is missing and what to teach today, and gives every child their own spoken lesson, in Marathi, Hindi or English, with or without internet.

**Try it:** open [chatr-sarvam-b79m.onrender.com](https://chatr-sarvam-b79m.onrender.com) and tap **नमुना वर्ग वापरून पहा** (Try with a made-up class). Change the language at the top. "Use sample notebooks" on the scan screen gives you four pages to check. The first visit can take a minute, while the free server wakes up.

![The start screen, a notebook from a new child, today's groups, a topic map and a lesson](docs/screens.png)

Made for the Sarvam Year-End Hackathon 2026, Open Initiative track.

## The problem

One teacher may have a whole class of children at different levels, a basic phone and poor internet. Marking takes hours, and it shows that an answer is wrong but not why. Many children have nobody to explain it at home.

## How it works

**For the teacher**

1. **Scan the pile.** Take a photo, turn the page. There is no child to pick: the app reads the name on each page. It says at once if a photo is blurred. Without internet, photos wait on the phone and are sent later.
2. **Settle only the doubts.** Two AI models read every page separately. The teacher is asked only where they disagree, one question at a time.
3. **Teach today's groups.** Children who need the same thing are put together, with a ten-minute activity that uses sticks, stones or chalk.
4. **Teach any topic.** Say or type a topic. AI maps what must be learnt before it, and the map shows where the class should start.
5. **Tell the parents** with a spoken message on WhatsApp.

**For the child**

Tap your picture, listen, and answer five questions. A wrong answer gets a hint. Two wrong answers bring an easier step first. Then pass the phone to a friend. All of this works without internet.

**At home, with no teacher**

A parent taps **घरी शिका** (Learn at home), gives a nickname and a class, and the child starts. There is no password or code. The lessons are the same, and the next one comes from the child's own answers. A home can't scan notebooks or ask for new topics.

## How it knows what a child needs next

- **Nothing about a topic is written in the code.** AI breaks a topic into small skills and says which ones each skill needs. The code only checks the map (no circles, no missing skills) and follows it. New topics join the same map, so what is known about a child carries over.
- **Each child has a memory.** Every answer, from a notebook or a lesson, updates the chance that the child knows that skill ([Bayesian knowledge tracing](https://en.wikipedia.org/wiki/Bayesian_knowledge_tracing)). The last misunderstanding is kept too.
- **To find the gap**, the app walks back from the mistake along the map to the first skill that is missing. If it has no evidence about a skill, it checks before it teaches.
- **To see whether it helps**, a child's first answers on a skill are compared with their latest.

See [`learning/memory.py`](learning/memory.py) and [`app/topics.py`](app/topics.py).

## Where Sarvam is used

| Product | What it does here | Code |
|---|---|---|
| Token Factory | `gemma4` and `qwen38-27b` read each page. `glm5.3` maps topics and reviews lessons. `gemma4` writes lessons and activities | [`app/pages.py`](app/pages.py), [`app/topics.py`](app/topics.py) |
| Sarvam 105B | Solves every lesson question again, so a wrong one is dropped | [`app/topics.py`](app/topics.py) |
| Bulbul | Reads lessons, instructions and messages for parents aloud | [`app/voice.py`](app/voice.py) |
| Saaras | Lets a child say the answer, and a teacher say a name or a topic | [`app/voice.py`](app/voice.py) |

**How mistakes by AI are kept out:** plain sums are marked by ordinary code, which overrules the AI. A lesson question is kept only if three models agree on the answer. Doubtful handwriting goes to the teacher.

## Made for slow phones and few rupees

| Measured in tests | |
|---|---|
| Page of homework, read by two models | about ₹0.2 to ₹0.3 |
| Lesson or recording | paid for once, then shared by every child |
| 30 computer-made notebook pages sent together | read in about 30 seconds, on a good connection |
| Whole app, first download | about 110 KB |
| Tap to next screen, on a phone slowed down six times | 0.2 seconds or less |
| Opening the app without internet | about 0.1 seconds on a computer |

## When things go wrong

- **No internet:** photos and lesson results wait on the phone, and are sent once each when the app is open and there is internet.
- **Sarvam is busy or down:** a page is tried again after 30 seconds, 2 minutes and 10 minutes.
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

- It hasn't been tried in a classroom, so we can't yet say how much it improves learning.
- The maps, and the Marathi and Hindi wording, still need a teacher's review.
- It starts with 26 maths skills for Class 1 to 5. Other topics can be mapped, but are less tested.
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

New maps and lessons can be added to the starting set with `python3 scripts/make_seed.py`.

To run the tests:

```
pip install -r requirements-dev.txt
python3 -m pytest
```

Set `TEST_DATABASE_URL` to an empty Postgres database to run them there too.

`render.yaml` describes the online version on Render. Set `DEMO=off` there to close the public demo.

## Built with

FastAPI, SQLite or Postgres, and plain JavaScript that installs on a phone with no app store. The lettering is [Baloo 2](https://github.com/EkType/Baloo2) by Ek Type, under the SIL Open Font License.
