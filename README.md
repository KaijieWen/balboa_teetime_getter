# Balboa Park Tee Time Bot (ForeUp)

Automated tee time finder/booking helper for **San Diego – Balboa Park (18-hole)** on the ForeUp platform.

> **Heads‑up**: Respect the course/ForeUp Terms of Service. This repo is for personal/educational use. Use responsibly.

---

## Features

- Robust selectors for the Balboa 18 tee‑sheet UI
- **Cross‑platform** paths and artifacts (no hard‑coded user home dirs)
- Environment‑driven config (`.env`) with safe defaults
- Optionally wait for the 7:00 PM PT daily “drop” (`WAIT_FOR_DROP=auto|force|skip`)
- Headless or headed runs (`HEADFUL=1` to see the browser)
- Persists a **session cookie** file at `.state/auth.json` captured via `login_recorder.py`
- Saves screenshots/logs under `artifacts/` on errors
- Twilight start times table for 2025 (configurable helper in code)

## Quickstart

### 1) Python & dependencies
- Python **3.9+** (macOS, Linux, Windows)
- Install packages:
```bash
pip install -r requirements.txt
python -m playwright install chromium
```

### 2) Create your `.env`
Copy the example and fill in credentials:
```bash
cp .env.example .env
# Edit .env with your FOREUP_EMAIL/FOREUP_PASSWORD, etc.
```

### 3) Record a login session (once per account/device, repeat when it expires)
```bash
# macOS/Linux
HEADFUL=1 python -m balboa_bot.login_recorder

# Windows PowerShell
$env:HEADFUL = "1"; python -m balboa_bot.login_recorder
```

This captures a ForeUp session into `.state/auth.json` (ignored by git).

### 4) Run the bot
```bash
# macOS/Linux
HEADFUL=1 WAIT_FOR_DROP=skip python -m balboa_bot.foreup_balboa_twilight_bot | tee -a run.log

# Windows PowerShell
$env:HEADFUL="1"; $env:WAIT_FOR_DROP="skip"; python -m balboa_bot.foreup_balboa_twilight_bot | tee -a run.log
```

Important environment variables (can be set in `.env`):
- `FOREUP_EMAIL`, `FOREUP_PASSWORD`: your account login
- `COURSE_URL`: ForeUp course URL (default: Balboa Park 18)
- `TEETIMES_URL`: direct hash route to tee‑sheet (usually `<COURSE_URL>#/teetimes`)
- `PARTY_SIZE`: `1|2|3|4` (default `2`)
- `PLAYER_NAMES`: optional comma‑separated names to prefill if UI supports it
- `WALK_OR_CART`: `Walk` (default) or `Cart`
- `TARGET_DATE`: target date like `2025-09-13` (default: **today + 7** days in America/Los_Angeles)
- `WAIT_FOR_DROP`: `auto` (wait until 7:00 PM PT if before), `force` (always wait), or `skip`
- `HEADFUL`: `1` for visible browser, `0` (default) for headless
- `STATE_DIR`, `ARTIFACTS_DIR`: override `.state` / `artifacts` if desired

### 5) Logs & screenshots
- Text logs: anything you pipe/redirect from `stdout`
- Error screenshots in `artifacts/`:
  - `landing_error.png`, `no_tiles_after_date.png`, `no_tiles_after_filters.png`, `no_tiles_after_refresh.png`, `no_twilight.png`, `confirm_error.png`

## Compatibility

- Tested with **Chromium** via Playwright on macOS, Ubuntu, and Windows.
- Uses only standard Python + `playwright`, `python-dotenv`, `pytz`.
- Paths handled with `pathlib`; no user‑specific absolute paths.

## Legal/Ethical

You are responsible for ensuring your usage complies with:
- Golf course policies and booking rules
- ForeUp’s Terms of Service and rate‑limiting
- Local laws regarding automation

Be courteous: set reasonable run frequencies; avoid abusive scraping or booking behavior.

## Troubleshooting

- **“portal did not load”**: verify network; try `HEADFUL=1` and watch console.
- **Login fails**: run `HEADFUL=1 python -m balboa_bot.login_recorder` again; credentials correct? 2FA? Captcha?
- **Date entered but tiles didn’t refresh**: site UI changed; try headed mode; increase timeouts.
- **No twilight found**: verify `twilight_start_minutes_2025` and `TARGET_DATE` are correct for the season.
- **Players/Holes not selected**: the script “best‑effort” clicks; UI variants may require tweaks.

## Development

- Lint: `python -m pip install ruff && ruff check .`
- Format: `python -m pip install black && black .`

## License

MIT (see `LICENSE`).
