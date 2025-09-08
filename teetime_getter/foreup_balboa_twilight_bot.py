#!/usr/bin/env python3
import asyncio, os, re, sys
from datetime import datetime, timedelta, date
from pathlib import Path

import pytz
from dotenv import load_dotenv
from playwright.async_api import async_playwright, TimeoutError as PWTimeout, Page

LA = pytz.timezone("America/Los_Angeles")

# Directories (portable; no personal paths)
STATE_DIR = Path(os.getenv("STATE_DIR", ".state"))
ARTIFACTS_DIR = Path(os.getenv("ARTIFACTS_DIR", "artifacts"))
AUTH_STATE = STATE_DIR / "auth.json"
STATE_DIR.mkdir(parents=True, exist_ok=True)
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

def _ss(name: str) -> str:
    """Build a screenshot path inside artifacts/."""
    return str(ARTIFACTS_DIR / name)

def log(msg: str) -> None:
    if os.getenv("DEBUG_LOG", "1") == "1":
        print(msg, flush=True)

# ---------- Balboa 18 Twilight (2025) ----------
def twilight_start_minutes_2025(d: date) -> int:
    if d.year != 2025:
        return 14 * 60 + 30
    from datetime import date as D
    if D(2025,1,1)  <= d <= D(2025,3,8):  return 12*60 + 30
    if D(2025,3,9)  <= d <= D(2025,5,31): return 14*60
    if D(2025,6,1)  <= d <= D(2025,8,10): return 15*60 + 30
    if D(2025,8,11) <= d <= D(2025,9,7):  return 15*60
    if D(2025,9,8)  <= d <= D(2025,9,28): return 14*60 + 30
    if D(2025,9,29) <= d <= D(2025,11,1): return 14*60
    if D(2025,11,2) <= d <= D(2025,12,31):return 12*60 + 30
    return 14*60 + 30

def now_la() -> datetime:
    return datetime.now(LA)

def default_target_date() -> date:
    return now_la().date() + timedelta(days=7)

def parse_time_text_to_minutes(tstr: str):
    m = re.search(r'(\d{1,2}):(\d{2})\s*([AP]M)', tstr, re.I)
    if not m:
        return None
    hh = int(m.group(1)) % 12
    mm = int(m.group(2))
    if m.group(3).upper() == "PM":
        hh += 12
    return hh * 60 + mm

async def wait_until_7pm_if_needed():
    mode = os.getenv("WAIT_FOR_DROP", "auto").lower().strip()
    if mode == "skip":
        log("WAIT_FOR_DROP=skip → not waiting for 7:00 PM PT.")
        return
    now = now_la()
    drop = now.replace(hour=19, minute=0, second=0, microsecond=0)
    if mode != "force" and now >= drop:
        log("Already past 7:00 PM PT; proceeding without wait.")
        return
    delta = (drop - now).total_seconds()
    log(f"Waiting {delta:.2f}s until 7:00:00 PT...")
    while True:
        now = now_la()
        if now >= drop:
            break
        # sleep in small increments to avoid CPU spin
        await asyncio.sleep(min(0.1, max(0.01, (drop - now).total_seconds() / 10)))
    log("Hit 7:00:00 PT.")

# ---------- Auth ----------
async def is_logged_out(page: Page) -> bool:
    try:
        has_login = (await page.locator('role=button[name=/log ?in|sign ?in/i]').count()) > 0 \
                    or (await page.locator('text=/\\bLog ?In\\b|\\bSign ?In\\b/i').count()) > 0
        has_account = (await page.locator('text=/\\bMy Account\\b|\\bLog Out\\b/i').count()) > 0
        return has_login and not has_account
    except:
        return False

async def try_click_login(page: Page):
    for sel in [
        'role=button[name=/log ?in|sign ?in/i]',
        'text=/\\bLog ?In\\b/i',
        'text=/\\bSign ?In\\b/i',
        'a[href*="login"]',
        'button:has-text("Log In"), button:has-text("Sign In")',
    ]:
        try:
            loc = page.locator(sel)
            if await loc.count() > 0:
                await loc.first.scroll_into_view_if_needed()
                await loc.first.click(timeout=3000)
                return True
        except:
            pass
    return False

async def find_login_frame(page: Page):
    try:
        for f in page.frames:
            try:
                if await f.locator('input[type="email"], input[name="email"]').count() > 0:
                    return f
            except:
                pass
    except:
        pass
    return None

async def perform_login(page: Page, email, password):
    log("Performing auto-login…")
    await try_click_login(page)
    frame = await find_login_frame(page)
    scope = frame if frame else page
    try:
        email_box = await scope.wait_for_selector('input[type="email"], input[name="email"]', timeout=8000)
    except:
        await try_click_login(page)
        frame = await find_login_frame(page)
        scope = frame if frame else page
        email_box = await scope.wait_for_selector('input[type="email"], input[name="email"]', timeout=8000)
    pw_box = await scope.wait_for_selector('input[type="password"]', timeout=8000)
    await email_box.fill(email); await pw_box.fill(password)
    for sel in [
        'role=button[name=/^(sign|log) ?in$/i]',
        'button:has-text("Log In")', 'button:has-text("Sign In")',
        'input[type="submit"]',
    ]:
        try:
            btn = scope.locator(sel)
            if await btn.count() > 0:
                await btn.first.click(timeout=3000); break
        except:
            pass
    else:
        await pw_box.press("Enter")
    try:
        await page.wait_for_load_state("networkidle", timeout=20000)
    except:
        pass
    logged_in = False
    try:
        if (await page.locator('text=/\\bMy Account\\b|\\bLog Out\\b/i').count()) > 0: logged_in = True
    except:
        pass
    if not logged_in:
        try:
            if (await page.locator('role=button[name=/log ?in|sign ?in/i]').count()) == 0: logged_in = True
        except:
            pass
    if logged_in:
        try:
            await page.context.storage_state(path=str(AUTH_STATE))
        except:
            pass
    log(f"Auto-login success={logged_in}")
    return logged_in

# ---------- Grid open ----------
async def wait_for_grid(page: Page):
    booking = page.locator("text=/\\bBooking as\\b/i").first
    players = page.locator("css=section:has-text('Players'), div:has-text('Players')").first
    holes   = page.locator("css=section:has-text('Holes'),   div:has-text('Holes')").first
    try:
        await booking.wait_for(timeout=8000)
    except:
        pass
    return (await booking.count()) > 0 or ((await players.count())>0 and (await holes.count())>0)

async def click_standard_teetimes(page: Page):
    for _ in range(3):
        for sel in [
            'button:has-text("STANDARD TEE TIMES")',
            'button:has-text("Standard Tee Times")',
            'a:has-text("STANDARD TEE TIMES")',
            'a:has-text("Standard Tee Times")',
            "xpath=//button[contains(normalize-space(.),'STANDARD TEE TIMES') or contains(normalize-space(.),'Standard Tee Times')]",
            "xpath=//a[contains(normalize-space(.),'STANDARD TEE TIMES') or contains(normalize-space(.),'Standard Tee Times')]",
        ]:
            loc = page.locator(sel)
            if await loc.count():
                try:
                    await loc.first.scroll_into_view_if_needed()
                    await loc.first.click(timeout=2000)
                    await asyncio.sleep(0.3)
                    if await wait_for_grid(page):
                        log("Tee-sheet grid loaded."); return True
                except:
                    pass
        try:
            found = await page.evaluate("""() => {
                const match = Array.from(document.querySelectorAll('a,button'))
                  .find(el => /standard tee times/i.test(el.textContent||''));
                if (match) { match.scrollIntoView({behavior:'instant', block:'center'}); match.click(); return true; }
                return false;
            }""")
            if found:
                await asyncio.sleep(0.5)
                if await wait_for_grid(page):
                    log("Tee-sheet grid loaded (forced click)."); return True
        except:
            pass
        try:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(0.4)
        except:
            pass
    return await wait_for_grid(page)

async def ensure_teetimes_grid(page: Page, teetimes_url: str):
    await page.goto(teetimes_url, wait_until="domcontentloaded")
    try:
        await page.wait_for_load_state("networkidle", timeout=8000)
    except:
        pass
    if await wait_for_grid(page):
        log("Grid already visible."); return True
    log("Landing panel detected; clicking STANDARD TEE TIMES…")
    ok = await click_standard_teetimes(page)
    if not ok:
        await page.screenshot(path=_ss("landing_error.png"), full_page=True)
        log("ERROR: Could not open tee-sheet grid (landing_error.png).")
    return ok

# ---------- Date change with commit ----------
async def snapshot_first_tile_text(page: Page) -> str:
    try:
        first = page.locator(r"text=/\b\d{1,2}:\d{2}\s*(AM|PM)\b/i").first
        if await first.count():
            return (await first.text_content() or "").strip()
    except:
        pass
    return ""

async def wait_tiles_changed(page: Page, old_first: str, timeout_ms: int) -> bool:
    end = datetime.utcnow().timestamp() + (timeout_ms/1000.0)
    while datetime.utcnow().timestamp() < end:
        new_first = await snapshot_first_tile_text(page)
        if new_first and new_first != old_first:
            return True
        await asyncio.sleep(0.3)
    return False

async def commit_date_change(page: Page, field_selector: str, mmddyyyy: str, ymd: str) -> bool:
    fld = await page.query_selector(field_selector)
    if not fld:
        return False
    await fld.scroll_into_view_if_needed()
    await fld.click()
    # clear
    if sys.platform == "darwin":
        await fld.press("Meta+A")
    else:
        await fld.press("Control+A")
    await fld.press("Backspace")
    # type
    attr_type = await fld.get_attribute("type")
    to_type = ymd if (attr_type or "").lower() == "date" else mmddyyyy
    await fld.type(to_type, delay=15)
    # events + enter + blur + outside click
    try:
        await page.evaluate("""(el)=>{el.dispatchEvent(new Event('input',{bubbles:true}));
                                     el.dispatchEvent(new Event('change',{bubbles:true}));}""", fld)
    except:
        pass
    try:
        await fld.press("Enter")
    except:
        pass
    try:
        await fld.blur()
    except:
        pass
    try:
        await page.locator("body").click(position={"x":10,"y":10})
    except:
        pass
    return True

async def set_date_and_wait(page: Page, target_dt: date) -> bool:
    mmddyyyy = target_dt.strftime("%m-%d-%Y")
    ymd = target_dt.strftime("%Y-%m-%d")
    old_first = await snapshot_first_tile_text(page)
    candidates = [
        'input[type="date"]',
        "label:has-text('Date') ~ input",
        "div:has-text('Date') input",
        'input[placeholder*="Date" i]',
        'input[name="date"]',
        'input[type="text"]',
        'input'
    ]
    for sel in candidates:
        try:
            ok = await commit_date_change(page, sel, mmddyyyy, ymd)
            if not ok:
                continue
            changed = await wait_tiles_changed(page, old_first, timeout_ms=12000)
            log(f"Date commit via {sel} -> tiles changed={changed}")
            if changed:
                return True
        except:
            continue
    # fallback: calendar cell click if present
    try:
        day = target_dt.day
        cal = page.locator("css=section:has-text('Date'), div:has-text('Date')").first
        if await cal.count():
            cell = cal.locator(f"xpath=.//td[normalize-space(.)='{day}' or .//button[normalize-space(.)='{day}']]").first
            await cell.click(timeout=1000)
            changed = await wait_tiles_changed(page, old_first, timeout_ms=12000)
            log(f"Date commit via calendar cell -> tiles changed={changed}")
            if changed:
                return True
    except:
        pass
    return False

# ---------- Players/Holes (robust selectors) ----------
async def click_players(page: Page, party_size: int) -> bool:
    xp = f"""xpath=//button[normalize-space(text())='{party_size}'
            and ../button[normalize-space(text())='1']
            and ../button[normalize-space(text())='2']
            and ../button[normalize-space(text())='3']
            and ../button[normalize-space(text())='4']
            and ../button[normalize-space(text())='Any']]"""
    btn = page.locator(xp).first
    if await btn.count():
        try:
            await btn.scroll_into_view_if_needed()
            await btn.click(timeout=1200)
            return True
        except:
            pass
        try:
            await page.evaluate("(el)=>{el.scrollIntoView({block:'center'}); el.click();}", await btn.element_handle())
            return True
        except:
            pass
    # fallback: scope by “Players” container
    for g in ["section:has-text('Players')", "div:has-text('Players')", "fieldset:has-text('Players')"]:
        group = page.locator(g).first
        if not await group.count():
            continue
        b = group.locator(f"xpath=.//button[normalize-space(text())='{party_size}']").first
        if await b.count():
            try:
                await b.scroll_into_view_if_needed()
                await b.click(timeout=1200)
                return True
            except:
                pass
    return False

async def click_holes_18(page: Page) -> bool:
    xp = """xpath=//button[normalize-space(text())='18'
           and ../button[normalize-space(text())='9']
           and ../button[normalize-space(text())='Both']]"""
    btn = page.locator(xp).first
    if await btn.count():
        try:
            await btn.scroll_into_view_if_needed()
            await btn.click(timeout=1200)
            return True
        except:
            pass
        try:
            await page.evaluate("(el)=>{el.scrollIntoView({block:'center'}); el.click();}", await btn.element_handle())
            return True
        except:
            pass
    for g in ["section:has-text('Holes')", "div:has-text('Holes')", "fieldset:has-text('Holes')"]:
        group = page.locator(g).first
        if not await group.count():
            continue
        b = group.locator("xpath=.//button[normalize-space(text())='18']").first
        if await b.count():
            try:
                await b.scroll_into_view_if_needed()
                await b.click(timeout=1200)
                return True
            except:
                pass
    return False

# ---------- Wait for any time tiles ----------
async def wait_for_time_tiles(page: Page, timeout_ms: int = 20000) -> bool:
    try:
        await page.locator(r"text=/\b\d{1,2}:\d{2}\s*(AM|PM)\b/i").first.wait_for(timeout=timeout_ms)
        return True
    except:
        return False

# ---------- Collect & Book (card-clickable skin) ----------
async def collect_twilight_slots(page: Page, twilight_min: int):
    """
    Gather all visible time tiles; DO NOT require a child 'Book' button.
    Return list of (minutes, '5:33pm', tile_element).
    """
    time_nodes = await page.locator(r"text=/\b\d{1,2}:\d{2}\s*(AM|PM)\b/i").all()
    results = []
    for n in time_nodes:
        try:
            t = (await n.text_content() or "").strip()
            mins = parse_time_text_to_minutes(t)
            if mins is None or mins < twilight_min:
                continue
            card = n.locator("xpath=ancestor::*[self::div or self::li or self::tr][1]")
            results.append((mins, t, card if await card.count() else n))
        except:
            pass
    results.sort(key=lambda x: x[0])
    return results

# ---------- Main ----------
async def main():
    load_dotenv()
    email = os.getenv("FOREUP_EMAIL","").strip()
    password = os.getenv("FOREUP_PASSWORD","").strip()
    course_url = os.getenv("COURSE_URL","https://foreupsoftware.com/index.php/booking/19348/1470").strip()
    teetimes_url = os.getenv("TEETIMES_URL", (course_url.split("#")[0] + "#/teetimes")).strip()
    party_size = int(os.getenv("PARTY_SIZE","2"))
    names = [n.strip() for n in os.getenv("PLAYER_NAMES","").split(",") if n.strip()]
    walk_or_cart = os.getenv("WALK_OR_CART","Walk").strip()
    td = os.getenv("TARGET_DATE","").strip()
    headful = os.getenv("HEADFUL","0").strip() == "1"

    target_dt = datetime.strptime(td, "%Y-%m-%d").date() if td else default_target_date()
    twilight_min = twilight_start_minutes_2025(target_dt)

    if not email or not password:
        print("Missing FOREUP_EMAIL/FOREUP_PASSWORD in .env"); sys.exit(2)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not headful, args=["--disable-blink-features=AutomationControlled"])
        ctx_kwargs = {"storage_state": str(AUTH_STATE)} if AUTH_STATE.exists() else {}
        ctx = await browser.new_context(**ctx_kwargs)
        page = await ctx.new_page()

        # Open + login
        try:
            await page.goto(course_url, wait_until="domcontentloaded", timeout=30000)
        except PWTimeout:
            print("ERROR: portal did not load."); await browser.close(); sys.exit(3)
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except:
            pass

        if await is_logged_out(page):
            if not await perform_login(page, email, password):
                await page.screenshot(path=_ss("login_error.png"), full_page=True)
                print("ERROR: Auto-login failed (see artifacts/login_error.png)."); await browser.close(); sys.exit(4)

        # Ensure tee-sheet grid
        ok = await ensure_teetimes_grid(page, teetimes_url)
        if not ok:
            print("ERROR: Could not reach tee-sheet grid; see artifacts/landing_error.png"); await browser.close(); sys.exit(7)

        # Facility (safe no-op if already correct)
        try:
            fac_select = page.locator("label:has-text('Facility') ~ select").first
            if await fac_select.count() == 0:
                fac_select = page.locator("select").first
            if await fac_select.count():
                try:
                    await fac_select.select_option(label=re.compile(r"Balboa Park 18 hole", re.I))
                    log("Facility set to Balboa Park 18 hole.")
                except:
                    pass
        except:
            pass

        # Date -> commit and wait for tiles to refresh
        if not await set_date_and_wait(page, target_dt):
            await page.screenshot(path=_ss("no_tiles_after_date.png"), full_page=True)
            print("ERROR: Date entered but tiles didn’t refresh (see artifacts/no_tiles_after_date.png).")
            await browser.close(); sys.exit(10)

        # Players / Holes (best effort)
        _ = await click_players(page, party_size)
        _ = await click_holes_18(page)

        # Make sure at least some tiles are visible now
        if not await wait_for_time_tiles(page, timeout_ms=15000):
            await page.screenshot(path=_ss("no_tiles_after_filters.png"), full_page=True)
            print("ERROR: No time tiles loaded after filters (see artifacts/no_tiles_after_filters.png).")
            await browser.close(); sys.exit(8)

        # Live drop wait/refresh (skip during tests)
        await wait_until_7pm_if_needed()
        await page.goto(teetimes_url, wait_until="domcontentloaded")
        try:
            await page.wait_for_load_state("networkidle", timeout=10000)
        except:
            pass
        for _ in range(9):
            if await wait_for_time_tiles(page, timeout_ms=5000):
                break
        else:
            await page.screenshot(path=_ss("no_tiles_after_refresh.png"), full_page=True)
            print("ERROR: No time tiles after refresh (see artifacts/no_tiles_after_refresh.png).")
            await browser.close(); sys.exit(9)

        # Collect (no 'Book' button requirement anymore)
        slots = await collect_twilight_slots(page, twilight_min)

        # Debug visibility
        try:
            all_times_nodes = await page.locator(r"text=/\b\d{1,2}:\d{2}\s*(AM|PM)\b/i").all()
            all_times = [((await n.text_content()) or "").strip() for n in all_times_nodes]
            print("Found times:", ", ".join([t for t in all_times if t]))
        except:
            pass

        if not slots:
            await page.screenshot(path=_ss("no_twilight.png"), full_page=True)
            print(f"No twilight tee time found for {target_dt}. Screenshot: artifacts/no_twilight.png")
            await browser.close(); sys.exit(5)

        hh, mm = divmod(twilight_min, 60)
        print(f"[Twilight ≥ {hh}:{mm:02d}] {len(slots)} eligible slots on {target_dt}: " +
              ", ".join([s[1] for s in slots]))

        # Book earliest by clicking the card itself
        chosen = slots[0][2]
        try:
            await chosen.scroll_into_view_if_needed()
            await chosen.click(timeout=1500)
        except:
            try:
                await page.locator(rf"text=/{re.escape(slots[0][1])}/i").first.click(timeout=1500)
            except:
                pass

        # Optional finalize (best effort)
        try:
            sel = page.locator('select, input[name="players"], input[aria-label*="players" i]')
            if await sel.count() > 0:
                el = sel.first
                tag = await el.evaluate("e => e.tagName")
                if tag == "SELECT":
                    await el.select_option(str(party_size))
                else:
                    await el.fill(str(party_size))
        except:
            pass
        try:
            if walk_or_cart.lower().startswith("walk"):
                await page.get_by_label(re.compile("walk", re.I)).check()
            else:
                await page.get_by_label(re.compile("cart", re.I)).check()
        except:
            pass

        # Confirm (if a confirm step exists)
        try:
            await page.get_by_role("button", name=re.compile("confirm|reserve|book|continue|checkout", re.I)).click(timeout=4000)
            await page.wait_for_load_state("networkidle", timeout=15000)
            print(f"SUCCESS: Booked earliest Twilight for {target_dt}")
            rc = 0
        except Exception as e:
            await page.screenshot(path=_ss("confirm_error.png"), full_page=True)
            print(f"FAILED TO CONFIRM: {e}. Screenshot: artifacts/confirm_error.png"); rc = 6

        await browser.close(); sys.exit(rc)

if __name__ == "__main__":
    asyncio.run(main())
