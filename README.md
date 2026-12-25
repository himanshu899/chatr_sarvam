# chatr_sarvam

**A maths helper for teachers in rural India.** The teacher photographs a child's homework. The app finds what the child hasn't understood and gives them the right practice next, in Marathi, Hindi or English.

**Try it:** open [chatr-sarvam-b79m.onrender.com](https://chatr-sarvam-b79m.onrender.com) and tap **Try the demo** (**डेमो पहा** in Marathi). It has made-up children, and "Use a sample page" gives you homework to check. The first visit can take a minute, while the free server wakes up.

![Class progress, checking a page in English, and checking a page in Marathi](docs/screens.png)

Made for the Sarvam Year-End Hackathon 2026, Open Initiative track.

## The problem

One teacher may have a whole class of children at different levels, little time, a basic phone and poor internet. Marking shows that an answer is wrong, but not why. A child who fails at borrowing may never have understood carrying.

## How it works

1. **Photograph the homework.** The phone shrinks the photo. Without internet, the photo waits on the phone and is sent later.
2. **Sarvam reads it**, in about 10 seconds.
3. **The teacher checks each answer beside the photo.** Nothing counts until they save. Ordinary code marks the sums, so marking is exact.
4. **The app picks the next topic.** It steps back to an earlier topic if the child hasn't yet shown they know it, and makes five practice questions.
5. **Progress is measured.** Each child's first answers on a topic are compared with their latest, and the class view shows who needs help with what.

The app covers 13 arithmetic topics for Class 3 to 5, with what must be learnt before each. See [`learning/concepts.py`](learning/concepts.py).

## Where Sarvam is used

| Product | What it does here | Code |
|---|---|---|
| Document AI | Reads the questions and the child's answers from a photo of handwriting | [`app/reader.py`](app/reader.py) |
| Bulbul | Reads instructions and practice questions aloud in three languages | [`app/voice.py`](app/voice.py) |
| Saaras | Lets the teacher say a child's name, a question or an answer instead of typing it | [`app/voice.py`](app/voice.py) |

**What we learnt:** on one page with faint pencil, Sarvam returned the right answer where the child had written a wrong one. That would hide exactly what a teacher needs to see, which is why the teacher check comes before anything counts. On a clear page with six wrong answers, it kept all six.

## Children's data

- Each teacher signs in and sees only their own class.
- A homework photo is deleted once its answers are checked. Voice recordings of the teacher are sent to Sarvam to be written down, and the app doesn't keep them.
- We left out attendance by face photo, because it needs children's biometric data.

## What it doesn't do yet

- Place value, decimals, money and word problems don't affect the next topic. The teacher can still mark them.
- The topic order and the Marathi and Hindi wording still need a teacher's review.
- It hasn't been tried in a classroom, so we can't yet say how much it improves learning.
- There is no password reset.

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

To run the tests:

```
pip install -r requirements-dev.txt
python3 -m pytest
```

Set `TEST_DATABASE_URL` to an empty Postgres database to run them there too.

`render.yaml` describes the online version on Render. Set `DEMO=off` there to close the public demo.

## Built with

FastAPI, SQLite or Postgres, and a plain web page that installs on a phone with no app store.
