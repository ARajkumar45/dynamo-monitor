# dynamo-monitor

Stealth task monitor for Handshake Project Dynamo. Checks for new available tasks every 10 minutes and auto-claims them.

## How it works

1. GitHub Actions runs every 10 min on a cron schedule
2. Opens a headless browser with your saved Google session
3. Navigates to your tasks page and clicks "Available tasks"
4. Takes a screenshot and compares it pixel-by-pixel against the previous run's baseline
5. If significant change detected (new tasks appeared): auto-claims the first task, then sends an urgent push notification to your phone
6. If no change: saves updated baseline and exits quietly

**No API interception. No DOM scraping. Just screenshots.** From the server's perspective, it looks like you opened Chrome and refreshed the page.

## Setup

### 1. Capture your session (one-time, lasts ~2-4 weeks)

```bash
pip install playwright
playwright install chromium
python setup_session.py
```

Log in with Google when the browser opens. Copy the base64 string it prints.

### 2. Add GitHub Secrets

Go to **Settings > Secrets > Actions** in this repo and add:

| Secret | Value |
|--------|-------|
| `HANDSHAKE_SESSION` | The base64 string from step 1 |
| `NTFY_TOPIC` | Your ntfy.sh topic name (e.g. `dynamo-raju-xyz`) |

### 3. Install ntfy app

Install [ntfy](https://ntfy.sh) on your phone and subscribe to your topic.

### 4. Done

The monitor starts automatically. You can also trigger it manually from the Actions tab.

## Config

In `monitor.py` you can adjust:

- `DIFF_THRESHOLD` — % of pixels that must change to trigger (default: 0.5%)
- `AUTO_CLAIM` — set to `False` if you only want notifications without auto-claim
