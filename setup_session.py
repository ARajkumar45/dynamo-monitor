"""
Dynamo Session Capture — run this ONCE on your local machine.
=====================================================================
Opens a real Chrome window -> you log in with Google -> saves the session.
The session lasts ~2-4 weeks before you need to re-run this.

Install:
  pip install playwright
  playwright install chromium

Run:
  python setup_session.py

It will print a base64 string. Copy that and add it as a GitHub Secret
named  HANDSHAKE_SESSION  in your dynamo-monitor repo.
"""

import base64, json, sys
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("Run:  pip install playwright && playwright install chromium")
    sys.exit(1)

FELLOW_ID  = "a1d39753-ae51-41df-8c86-2b7e73c6bd6b"
TARGET_URL = f"https://ai.joinhandshake.com/fellow/{FELLOW_ID}/tasks"
OUT_FILE   = Path("session.json")

print("=" * 60)
print("Dynamo Session Capture")
print("=" * 60)
print()
print("A Chrome browser will open.")
print("Log in with your Google account as you normally would.")
print("Once you see your TASK LIST page, come back here and")
print("press ENTER to save the session.")
print()
input("Press ENTER to open the browser...")

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=False, slow_mo=100)
    ctx     = browser.new_context()
    page    = ctx.new_page()

    print(f"\nOpening: {TARGET_URL}")
    page.goto(TARGET_URL)

    print()
    print("Log in with Google in the browser window.")
    print("Once you can see your task list, come back here.")
    print()
    input("Press ENTER after you're logged in and see your tasks...")

    state = ctx.storage_state()
    OUT_FILE.write_text(json.dumps(state))
    browser.close()

b64 = base64.b64encode(OUT_FILE.read_bytes()).decode()

print()
print("=" * 60)
print("Session saved!")
print("=" * 60)
print()
print("Add this as a GitHub Secret named  HANDSHAKE_SESSION :")
print("  Go to: https://github.com/ARajkumar45/dynamo-monitor/settings/secrets/actions")
print("  Click: New repository secret")
print("  Name:  HANDSHAKE_SESSION")
print("  Value: (paste below)")
print()
print(b64)
print()
print("After adding the secret the monitor starts automatically.")
