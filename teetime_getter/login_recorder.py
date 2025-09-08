#!/usr/bin/env python3
import asyncio, os
from pathlib import Path
from playwright.async_api import async_playwright

COURSE_URL = os.getenv("COURSE_URL", "https://foreupsoftware.com/index.php/booking/19348/1470")
STATE_DIR = Path(os.getenv("STATE_DIR", ".state"))
AUTH_STATE = STATE_DIR / "auth.json"

async def main():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    headful = os.getenv("HEADFUL", "1") == "1"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not headful, args=["--disable-blink-features=AutomationControlled"])
        ctx = await browser.new_context()
        page = await ctx.new_page()
        print("Opening booking portal…")
        await page.goto(COURSE_URL, wait_until="domcontentloaded")

        print("\n=== ACTION REQUIRED ===")
        print("1) Click the site’s Login / Sign In button.")
        print("2) Complete email+password and verify you are fully logged in (see your name / account).")
        print("3) Navigate back to the Balboa 18 tee-sheet (if redirected).")
        input("\nWhen you are fully logged in and on the booking page, press ENTER here to save session…")

        await ctx.storage_state(path=str(AUTH_STATE))
        print(f"Saved logged-in state to {AUTH_STATE}")
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
