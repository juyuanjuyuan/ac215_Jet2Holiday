import asyncio, sys
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=float(sys.argv[2]) if len(sys.argv) > 2 else 1.0)
        await pg.goto("file:///home/claude/arch/arch.html"); await pg.wait_for_timeout(400)
        await pg.screenshot(path=sys.argv[1]); await b.close()
asyncio.run(main())
