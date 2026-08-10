"""
Dynamo Task Monitor — Cloud Edition (Google SSO)
=================================================
Runs inside GitHub Actions every 10 minutes.
Uses a saved browser session (Google OAuth) to check for new tasks.
Sends phone push notification via ntfy when a new task appears.
"""

import os, json, sys, base64, time, urllib.request, urllib.error
from pathlib import Path

SESSION_B64  = os.environ["HANDSHAKE_SESSION"]
NTFY_TOPIC   = os.environ["NTFY_TOPIC"]

FELLOW_ID    = "a1d39753-ae51-41df-8c86-2b7e73c6bd6b"
BASE_URL     = "https://ai.joinhandshake.com"
TASKS_URL    = f"{BASE_URL}/fellow/{FELLOW_ID}/tasks"
NTFY_URL     = f"https://ntfy.sh/{NTFY_TOPIC}"

STATE_FILE   = Path("seen_tasks.json")
SESSION_FILE = Path("session.json")


def load_seen() -> set:
    if STATE_FILE.exists():
        try:
            return set(json.loads(STATE_FILE.read_text()).get("ids", []))
        except Exception:
            pass
    return set()


def save_seen(ids: set):
    STATE_FILE.write_text(json.dumps({"ids": list(ids)}, indent=2))


def notify(new_tasks: list):
    count  = len(new_tasks)
    titles = ", ".join(t.get("title") or str(t.get("id", ""))[:40] for t in new_tasks[:3])
    if count > 3:
        titles += f" +{count - 3} more"
    msg   = f"{titles}\n\nClaim now: {TASKS_URL}".encode()
    title = f"\U0001f6a8 {count} New Dynamo Task{'s' if count > 1 else ''}!".encode()
    req = urllib.request.Request(
        NTFY_URL, data=msg,
        headers={"Title": title, "Priority": "urgent", "Tags": "rotating_light,briefcase"},
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=10)
        print(f"Push sent -> ntfy/{NTFY_TOPIC}")
    except urllib.error.URLError as e:
        print(f"ntfy failed: {e}")


def fetch_tasks():
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    SESSION_FILE.write_bytes(base64.b64decode(SESSION_B64.encode()))
    tasks, captured = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            storage_state=str(SESSION_FILE),
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            viewport={"width": 1280, "height": 800},
        )
        page = ctx.new_page()
        def on_response(resp):
            try:
                if "task" in resp.url.lower() and resp.status == 200:
                    body = resp.json()
                    items = body if isinstance(body, list) else None
                    if not items and isinstance(body, dict):
                        for k in ("tasks", "data", "results", "items"):
                            if isinstance(body.get(k), list):
                                items = body[k]; break
                    if items:
                        captured.append(items)
            except Exception:
                pass
        page.on("response", on_response)
        print(f"Loading: {TASKS_URL}")
        try:
            page.goto(TASKS_URL, wait_until="networkidle", timeout=30_000)
        except PWTimeout:
            print("Page load timed out — partial content may still be available")
        current_url = page.url
        print(f"Landed on: {current_url}")
        if any(kw in current_url for kw in ("login", "access", "auth", "signin")):
            print("Session expired — re-run setup_session.py and update HANDSHAKE_SESSION secret")
            browser.close()
            return None
        time.sleep(2)
        if captured:
            tasks = captured[0]
            print(f"{len(tasks)} task(s) from API intercept")
        else:
            page.wait_for_load_state("networkidle", timeout=15_000)
            for sel in ["[data-testid*='task']","[class*='task-card']","[class*='TaskCard']",
                        "[class*='task-item']","article","[role='listitem']","li[class*='task']"]:
                cards = page.query_selector_all(sel)
                if cards:
                    for card in cards:
                        text = (card.inner_text() or "").strip()
                        tid  = card.get_attribute("data-id") or card.get_attribute("id") or text[:80]
                        if text:
                            tasks.append({"id": tid, "title": text[:120]})
                    break
            if not tasks:
                raw = page.inner_text("body").splitlines()
                kws = ("task","debug","fix","implement","build","inspect","repair","scheduler","simulation","benchmark")
                tasks = [{"id": ln[:80], "title": ln[:120]} for ln in raw
                         if len(ln.strip()) > 15 and any(k in ln.lower() for k in kws)][:30]
        browser.close()
    SESSION_FILE.unlink(missing_ok=True)
    return tasks


def main():
    print("=" * 55)
    print("Dynamo Task Monitor — GitHub Actions")
    print("=" * 55)
    seen = load_seen()
    first_run = len(seen) == 0
    print(f"Previously tracked tasks: {len(seen)}")
    tasks = fetch_tasks()
    if tasks is None:
        notify([{"title": "Session expired — re-run setup_session.py and update HANDSHAKE_SESSION secret"}])
        sys.exit(0)
    if not tasks:
        print("No tasks parsed — page structure may have changed.")
        sys.exit(0)
    current_ids = {str(t.get("id") or t.get("title", ""))[:80] for t in tasks}
    if first_run:
        print(f"First run — baseline of {len(current_ids)} task(s) saved. No alert sent.")
        save_seen(current_ids)
        sys.exit(0)
    new_ids   = current_ids - seen
    new_tasks = [t for t in tasks if str(t.get("id") or t.get("title", ""))[:80] in new_ids]
    if new_tasks:
        print(f"{len(new_tasks)} NEW task(s) found!")
        for t in new_tasks:
            print(f"  -> {t.get('title') or t.get('id')}")
        notify(new_tasks)
        seen.update(new_ids)
    else:
        print("No new tasks.")
    save_seen(seen)
    print("Done.")


if __name__ == "__main__":
    main()
