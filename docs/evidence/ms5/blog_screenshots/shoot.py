"""Screenshot the pages at 1280 px, 2x, dark, in headless Chrome (README.md)."""
import asyncio, sys
from playwright.async_api import async_playwright
BASE = "http://localhost:3077"
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
JOBS = [  # name, path, viewport height, clip height (css px) or None = viewport
    ("home", "/", 820, None),
    ("ledger_mkc", "/companies/0000063754", 900, None),
    ("claim_mkc_fy2025", "/claims/610cdb2704cbdfa850f0%231", 900, None),
    ("claim_mkc_fy2022", "/claims/2d1e043708d923028961%231", 900, None),
    ("claim_mkc_fy2026", "/claims/8d3c1b4fe24794c65672%231", 900, None),
]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for name, path, h, _ in JOBS:
            pg = await b.new_page(viewport={"width": 1280, "height": h}, device_scale_factor=2, color_scheme="dark")
            await pg.goto(BASE + path, wait_until="networkidle")
            await pg.wait_for_timeout(800)
            await pg.screenshot(path=f"{OUT}/{name}_full.png", full_page=True)
            await pg.screenshot(path=f"{OUT}/{name}.png")
            await pg.close()
        await b.close()
asyncio.run(main())
