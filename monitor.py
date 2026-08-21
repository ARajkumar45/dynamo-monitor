"""
Dynamo Task Monitor v2 — Stealth Edition
==========================================
Runs inside GitHub Actions every 10 minutes.
Uses screenshot pixel-diff instead of API interception or DOM scraping.
Zero fingerprint: no DOM queries, no CSS selectors, no JavaScript execution.
Pure navigation + screenshot + coordinate clicks — like a human.
Auto-claims the first available task when detected.
Sends phone push notification via ntfy.

Active window: 3:00 PM IST to 5:00 AM IST daily (skips outside this range).
"""

import os, json, sys, base64, time, urllib.request, urllib.error
from pathlib import Path
from datetime import datetime, timezone, timedelta

# ── Config ──────────────────────────────────────────────────────────
SESSION_B64    = os.environ["HANDSHAKE_SESSION"]
NTFY_TOPIC     = os.environ["NTFY_TOPIC"]

FELLOW_ID      = "a1d39753-ae51-41df-8c86-2b7e73c6bd6b"
BASE_URL       = "https://ai.joinhandshake.com"
TASKS_URL      = f"{BASE_URL}/fellow/{FELLOW_ID}/tasks"
NTFY_URL       = f"https://ntfy.sh/{NTFY_TOPIC}"

SESSION_FILE   = Path("session.json")
BASELINE_IMG   = Path("baseline.png")
DIFF_THRESHOLD = 0.5   # % of pixels that must change to trigger alert

AUTO_CLAIM     = True   # attempt to claim the first available task

# IST = UTC + 5:30
IST = timezone(timedelta(hours=5, minutes=30))

# ── Coordinate map (from the Handshake UI at 1280x800 viewport) ────
# These are the pixel positions of key UI elements.
# "Available tasks" tab button
AVAILABLE_TAB_XY = (493, 183)
# First task card in the list (center of where it appears)
FIRST_TASK_XY    = (400, 280)
# Approximate claim/accept button location on task detail page
CLAIM_BUTTON_XY  = (1085, 157)


# ── Time window check ──────────────────────────────────────────────
def in_active_window() -> bool:
    """Return True if current IST time is between 3:00 PM and 5:00 AM."""
    now_ist = datetime.now(IST)
    hour = now_ist.hour
    # Active: 15:00 (3 PM) to 23:59, and 00:00 to 04:59 (5 AM)
    return hour >= 15 or hour < 5


# ── Helpers ─────────────────────────────────────────────────────────
def notify(title: str, msg: str, priority: str = "urgent"):
    """Send push notification via ntfy.sh."""
    req = urllib.request.Request(
        NTFY_URL, data=msg.encode(),
        headers={
            "Title":    title.encode(),
            "Priority": priority,
            "Tags":     "rotating_light,briefcase",
        },
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=10)
        print(f"  Push sent -> ntfy/{NTFY_TOPIC}")
    except urllib.error.URLError as e:
        print(f"  ntfy failed: {e}")


def pixel_diff(img_a_path: Path, img_b_path: Path) -> float:
    """Return the percentage of pixels that differ between two images."""
    from PIL import Image
    import numpy as np

    a = np.array(Image.open(img_a_path).convert("RGB"))
    b = np.array(Image.open(img_b_path).convert("RGB"))

    # Handle different sizes — resize b to match a
    if a.shape != b.shape:
        b_img = Image.open(img_b_path).convert("RGB").resize(
            (a.shape[1], a.shape[0]), Image.LANCZOS
        )
        b = np.array(b_img)

    # Per-pixel difference (threshold of 30 to ignore compression noise)
    diff = np.abs(a.astype(int) - b.astype(int))
    changed_pixels = np.any(diff > 30, axis=2)
    pct = (changed_pixels.sum() / changed_pixels.size) * 100
    return round(pct, 2)


# ── Browser session ─────────────────────────────────────────────────
def restore_session():
    """Decode the base64 session secret to a JSON file."""
    SESSION_FILE.write_bytes(base64.b64decode(SESSION_B64.encode()))


def is_login_page(page) -> bool:
    """Return True if we got redirected to a login page."""
    url = page.url
    return any(kw in url for kw in ("login", "access", "auth", "signin"))


# ── Auto-claim (coordinate-based, zero DOM interaction) ─────────────
def attempt_claim(page) -> bool:
    """
    Try to claim the first available task using pure coordinate clicks.
    No DOM queries, no CSS selectors, no JavaScript — just mouse clicks
    at known positions, exactly like a human would.
    Returns True if a claim was attempted.
    """
    print("  Attempting auto-claim via coordinate clicks...")

    # Click the first task card
    print(f"  Clicking first task card at {FIRST_TASK_XY}...")
    page.mouse.click(FIRST_TASK_XY[0], FIRST_TASK_XY[1])
    time.sleep(3)

    # Take a screenshot to see what the detail page looks like
    page.screenshot(path="after_task_click.png")
    print("  Screenshot after task click saved.")

    # Click the claim/accept button area
    print(f"  Clicking claim button area at {CLAIM_BUTTON_XY}...")
    page.mouse.click(CLAIM_BUTTON_XY[0], CLAIM_BUTTON_XY[1])
    time.sleep(3)

    # Final screenshot for evidence
    page.screenshot(path="claim_result.png")
    print("  Claim attempted — screenshot saved as claim_result.png")
    return True


# ── Main monitor ────────────────────────────────────────────────────
def run_monitor():
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

    # ── Time window check ──
    if not in_active_window():
        now_ist = datetime.now(IST).strftime("%I:%M %p IST")
        print(f"  Outside active window (current: {now_ist}). Skipping.")
        return

    now_ist = datetime.now(IST).strftime("%I:%M %p IST")
    print(f"  Current time: {now_ist} — within active window.")

    restore_session()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            storage_state=str(SESSION_FILE),
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
        )
        page = ctx.new_page()

        # ── Step 1: Navigate to tasks page ──
        print("  Loading tasks page...")
        try:
            page.goto(TASKS_URL, wait_until="networkidle", timeout=30_000)
        except PWTimeout:
            print("  Page load timed out — continuing with partial content")

        if is_login_page(page):
            print("  Session expired!")
            browser.close()
            notify(
                "Session Expired",
                "Re-run setup_session.py and update HANDSHAKE_SESSION secret.",
                priority="high",
            )
            return

        # ── Step 2: Click "Available tasks" tab (coordinate click) ──
        print(f"  Clicking 'Available tasks' tab at {AVAILABLE_TAB_XY}...")
        page.mouse.click(AVAILABLE_TAB_XY[0], AVAILABLE_TAB_XY[1])
        time.sleep(3)

        try:
            page.wait_for_load_state("networkidle", timeout=15_000)
        except PWTimeout:
            pass

        time.sleep(2)

        # ── Step 3: Take screenshot ──
        current_img = Path("current.png")
        page.screenshot(path=str(current_img))
        print("  Screenshot captured.")

        # ── Step 4: Compare with baseline ──
        if not BASELINE_IMG.exists():
            print("  First run — saving baseline. No alert sent.")
            current_img.rename(BASELINE_IMG)
            browser.close()
            return

        diff_pct = pixel_diff(BASELINE_IMG, current_img)
        print(f"  Pixel diff: {diff_pct}%  (threshold: {DIFF_THRESHOLD}%)")

        if diff_pct < DIFF_THRESHOLD:
            print("  No significant change detected.")
            # Update baseline (keeps it fresh for minor UI shifts)
            current_img.replace(BASELINE_IMG)
            browser.close()
            return

        # ── Step 5: Change detected! ──
        print(f"  *** CHANGE DETECTED ({diff_pct}% pixels changed) ***")

        # ── Step 6: Auto-claim if enabled ──
        claim_attempted = False
        if AUTO_CLAIM:
            claim_attempted = attempt_claim(page)

        # ── Step 7: Notify ──
        if claim_attempted:
            notify(
                "Task Auto-Claimed!",
                f"New task detected and claim attempted ({diff_pct}% diff).\n\nVerify: {TASKS_URL}",
            )
        else:
            notify(
                "New Tasks Available!",
                f"Change detected ({diff_pct}% diff).\n\nClaim now: {TASKS_URL}",
            )

        # Update baseline with the new state
        current_img.replace(BASELINE_IMG)
        browser.close()

    SESSION_FILE.unlink(missing_ok=True)


# ── Entry point ─────────────────────────────────────────────────────
def main():
    print("=" * 55)
    print("Dynamo Task Monitor v2 — Stealth Edition")
    print("=" * 55)
    run_monitor()
    print("Done.")


if __name__ == "__main__":
    main()
