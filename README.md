# chatr_sarvam


Helps a teacher find what each child in Class 3 to 5 has not understood in maths, and what they should practise next.

The teacher photographs homework, Sarvam reads it, and the teacher checks each answer against the photo. Only checked answers count towards a child's progress.

**Try it:** open https://chatr-sarvam-b79m.onrender.com and tap "Try the demo". It has made-up children and a sample homework page. The first visit can take a minute, while the free server wakes up.

## Run it

```
pip install -r requirements.txt
export SARVAM_API_KEY=...
export SIGNUP_CODE=...   # teachers type this once to make an account
uvicorn app.main:app
```

Open http://127.0.0.1:8000 and make a teacher account. Each teacher sees only their own class. Children's names and answers are saved in `data/`, which git ignores, or in Postgres if `DATABASE_URL` is set. A homework photo is deleted once its answers are checked.

The screens are in Marathi, Hindi and English, and Sarvam reads instructions and practice questions aloud. If there is no internet, homework photos wait on the phone and are sent when the app is next opened online. On a phone, offline use needs the app to be served over HTTPS.

Run the tests with `pip install -r requirements-dev.txt` and `python3 -m pytest`. Set `TEST_DATABASE_URL` to an empty Postgres database to run them there too.

`render.yaml` describes the online version on Render. Set `DEMO=off` there to close the public demo.
