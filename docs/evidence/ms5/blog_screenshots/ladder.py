"""Screenshot the Ladder page's "How often each tier came true" section (deployed frontend, saved live API answers)."""
import asyncio, sys
from playwright.async_api import async_playwright
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
JS = r"""() => {
  const h = [...document.querySelectorAll('h2,h3')].find(e => e.textContent.trim() === 'How often each tier came true');
  const sec = h.closest('section') || h.parentElement;
  const kids = [...sec.children].map(e => [e.tagName, e.className, e.textContent.slice(0, 50)]);
  const g = sec.querySelector('.ladder-grid').getBoundingClientRect();
  return {kids, bottom: g.bottom + scrollY + 20};
}"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1100, "height": 900}, device_scale_factor=2, color_scheme="dark")
        await pg.goto("http://localhost:3077/ladder", wait_until="networkidle"); await pg.wait_for_timeout(500)
        box = await pg.evaluate(JS); print(box)
        # the top of the page (nav, title, metric) down to the tiers; the tier-0 callout and the selection table stay below
        await pg.screenshot(path=f"{OUT}/app_ladder_revenue.png", full_page=True, clip={"x": 0, "y": 0, "width": 1100, "height": box["bottom"]})
        await b.close()
asyncio.run(main())
