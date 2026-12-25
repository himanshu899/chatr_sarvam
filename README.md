# chatr_sarvam


Helps a teacher find what each child in Class 3 to 5 has not understood in maths, and what they should practise next.

The teacher photographs homework, Sarvam reads it, and the teacher checks each answer against the photo. Only checked answers count towards a child's progress.

## Run it

```
pip install -r requirements.txt
export SARVAM_API_KEY=...
uvicorn app.main:app
```

Open http://127.0.0.1:8000. There is no login yet, so keep it on your own computer. Children's names and photos are saved in `data/`, which git ignores.

The screens are in Marathi, Hindi and English, and Sarvam reads instructions and practice questions aloud. If there is no internet, homework photos wait on the phone and are sent when the app is next opened online. On a phone, offline use needs the app to be served over HTTPS.

Run the tests with `pip install -r requirements-dev.txt` and `python3 -m pytest`.
