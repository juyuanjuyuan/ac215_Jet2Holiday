"""Screenshot the home page's first screen at 1200 x 675 (2x, then 1200 x 675 JPG) as the blog's cover."""
import asyncio, sys
from playwright.async_api import async_playwright
from PIL import Image
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1200, "height": 675}, device_scale_factor=2, color_scheme="dark")
        await pg.goto("http://localhost:3077/", wait_until="networkidle"); await pg.wait_for_timeout(800)
        await pg.screenshot(path=f"{OUT}/home_2x.png")
        await b.close()
    Image.open(f"{OUT}/home_2x.png").convert("RGB").resize((1200, 675), Image.LANCZOS).save(f"{OUT}/cover.jpg", quality=90)
asyncio.run(main())
