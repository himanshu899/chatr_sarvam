"""Keeps the free online server from falling asleep while the hackathon is judged.

Render's free servers stop after 15 quiet minutes, and the next visitor then waits about a minute.
Until the date below, the app opens its own public page every 10 minutes. This does nothing on your own computer.
"""
import os
import threading
import time

import requests

UNTIL = "2027-01-10"  # it uses the free hours that all apps in the Render workspace share, so it must end
EVERY = 600


def _visit(url):
    while time.strftime("%Y-%m-%d") < UNTIL:
        time.sleep(EVERY)
        try:
            requests.get(f"{url}/health", timeout=60)
        except requests.RequestException:
            pass  # the next visit may work


def start():
    if url := os.environ.get("RENDER_EXTERNAL_URL"):  # set by Render
        threading.Thread(target=_visit, args=(url,), daemon=True).start()
